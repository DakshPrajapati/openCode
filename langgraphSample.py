"""
Production-level LangGraph Chatbot with Planning Mode and Tool Integration
Implements multi-step planning with tool execution capabilities.
"""

from typing import TypedDict, Annotated, Sequence, Literal, Optional
from langgraph.graph import StateGraph, END
from langgraph.checkpoint.memory import MemorySaver
from langgraph.prebuilt import ToolNode
from langchain_anthropic import ChatAnthropic
from langchain_core.messages import BaseMessage, HumanMessage, AIMessage, SystemMessage, ToolMessage
from langchain_core.tools import tool
import operator
import json
import requests


# ============================================================================
# TOOL DEFINITIONS
# ============================================================================

@tool
def search_web(query: str) -> str:
    """Search the web for information. Use this for current events, facts, or research."""
    # In production, use actual search API (Tavily, Serper, etc.)
    return f"Search results for '{query}': [Mock results - integrate real search API]"


@tool
def calculate(expression: str) -> str:
    """Perform mathematical calculations. Example: '2 + 2' or '(10 * 5) / 2'"""
    try:
        # Safe eval for math only
        result = eval(expression, {"__builtins__": {}}, {})
        return f"Result: {result}"
    except Exception as e:
        return f"Error calculating: {str(e)}"


@tool
def get_weather(location: str) -> str:
    """Get current weather for a location."""
    # In production, use real weather API
    return f"Weather in {location}: 72°F, Sunny (Mock data - integrate weather API)"


@tool
def fetch_url(url: str) -> str:
    """Fetch content from a URL."""
    try:
        response = requests.get(url, timeout=10)
        return response.text[:500]  # Return first 500 chars
    except Exception as e:
        return f"Error fetching URL: {str(e)}"


@tool
def query_database(query: str) -> str:
    """Query a database with SQL. Use for data retrieval."""
    # In production, connect to actual database
    return f"Database query result for '{query}': [Mock results - integrate real DB]"


@tool
def send_email(to: str, subject: str, body: str) -> str:
    """Send an email to a recipient."""
    # In production, use email service
    return f"Email sent to {to} with subject '{subject}' (Mock - integrate email service)"


@tool
def file_operations(operation: str, path: str, content: Optional[str] = None) -> str:
    """Perform file operations: read, write, delete."""
    # In production, implement safe file handling
    return f"File operation '{operation}' on {path} (Mock - implement safely)"


# Combine all tools
tools = [
    search_web,
    calculate,
    get_weather,
    fetch_url,
    query_database,
    send_email,
    file_operations
]


# ============================================================================
# STATE DEFINITION
# ============================================================================

class AgentState(TypedDict):
    """State schema for the planning agent with tools."""
    messages: Annotated[Sequence[BaseMessage], operator.add]
    plan: str  # Current plan
    plan_steps: list[dict]  # Structured steps with tool requirements
    current_step: int  # Step being executed
    execution_results: list[dict]  # Results from each step with tool info
    final_answer: str  # Final response
    mode: Literal["direct", "planning"]  # Operating mode
    available_tools: list[str]  # Tools available for this session


# ============================================================================
# PLANNER NODE WITH TOOL AWARENESS
# ============================================================================

async def planner_node(state: AgentState) -> dict:
    """
    Creates a detailed execution plan that identifies which tools to use for each step.
    """
    llm = ChatAnthropic(model="claude-sonnet-4-20250514", temperature=0)
    llm_with_tools = llm.bind_tools(tools)
    
    user_message = [msg for msg in state["messages"] if isinstance(msg, HumanMessage)][-1]
    
    # Get tool descriptions
    tool_descriptions = "\n".join([
        f"- {t.name}: {t.description}" for t in tools
    ])
    
    planning_prompt = f"""You are a planning expert with access to tools. Break down this request into clear, executable steps.

AVAILABLE TOOLS:
{tool_descriptions}

User Request: {user_message.content}

Create a detailed plan with:
1. Clear numbered steps
2. Which tool(s) to use for each step (if any)
3. Expected outcome for each step
4. Dependencies between steps

Format your response as:
PLAN:
[Your overall strategy]

STEPS:
1. [Step description] - Tool: [tool_name or "none"] - Expected: [outcome]
2. [Step description] - Tool: [tool_name or "none"] - Expected: [outcome]
...

REASONING:
[Why this approach and these tools will work]"""

    response = await llm.ainvoke([SystemMessage(content=planning_prompt)])
    
    # Parse the plan into structured steps
    plan_text = response.content
    steps = parse_plan_steps_with_tools(plan_text)
    
    return {
        "plan": plan_text,
        "plan_steps": steps,
        "current_step": 0,
        "execution_results": [],
    }


def parse_plan_steps_with_tools(plan_text: str) -> list[dict]:
    """Parse plan text into structured steps with tool information."""
    steps = []
    lines = plan_text.split('\n')
    in_steps_section = False
    
    for line in lines:
        if 'STEPS:' in line:
            in_steps_section = True
            continue
        
        if 'REASONING:' in line:
            break
            
        if in_steps_section and line.strip():
            if line.strip()[0].isdigit():
                parts = line.split('.', 1)
                if len(parts) > 1:
                    step_content = parts[1].strip()
                    
                    # Extract tool
                    tool_name = "none"
                    if " - Tool:" in step_content:
                        before_tool, after_tool = step_content.split(" - Tool:", 1)
                        step_content = before_tool.strip()
                        
                        if " - Expected:" in after_tool:
                            tool_part, expected_part = after_tool.split(" - Expected:", 1)
                            tool_name = tool_part.strip()
                            expected = expected_part.strip()
                        else:
                            tool_name = after_tool.strip()
                            expected = ""
                    else:
                        expected = ""
                        if " - Expected:" in step_content:
                            step_content, expected = step_content.split(" - Expected:", 1)
                    
                    steps.append({
                        "description": step_content.strip(),
                        "tool": tool_name,
                        "expected": expected.strip(),
                        "status": "pending"
                    })
    
    return steps


# ============================================================================
# EXECUTOR NODE WITH TOOL EXECUTION
# ============================================================================

async def executor_node(state: AgentState) -> dict:
    """
    Executes the current step of the plan using tools when needed.
    """
    llm = ChatAnthropic(model="claude-sonnet-4-20250514", temperature=0)
    llm_with_tools = llm.bind_tools(tools)
    
    current_step_idx = state["current_step"]
    
    if current_step_idx >= len(state["plan_steps"]):
        return {"current_step": current_step_idx}
    
    current_step = state["plan_steps"][current_step_idx]
    previous_results = state["execution_results"]
    
    execution_prompt = f"""Execute this step from the plan. Use tools when specified.

OVERALL PLAN:
{state['plan']}

CURRENT STEP ({current_step_idx + 1}):
Description: {current_step['description']}
Recommended Tool: {current_step['tool']}
Expected Outcome: {current_step['expected']}

PREVIOUS RESULTS:
{json.dumps(previous_results, indent=2) if previous_results else "None yet"}

Execute this step. If a tool is recommended, use it. Provide the result."""

    # Create a message list for tool execution
    messages = [SystemMessage(content=execution_prompt)]
    
    # First LLM call - may request tool use
    response = await llm_with_tools.ainvoke(messages)
    messages.append(response)
    
    # Handle tool calls if any
    tool_results = []
    while response.tool_calls:
        # Execute tools
        for tool_call in response.tool_calls:
            tool_name = tool_call["name"]
            tool_args = tool_call["args"]
            
            # Find and execute the tool
            tool_func = next((t for t in tools if t.name == tool_name), None)
            if tool_func:
                result = tool_func.invoke(tool_args)
                tool_results.append({
                    "tool": tool_name,
                    "args": tool_args,
                    "result": result
                })
                
                # Add tool result to messages
                messages.append(
                    ToolMessage(
                        content=str(result),
                        tool_call_id=tool_call["id"]
                    )
                )
        
        # Get next response from LLM
        response = await llm_with_tools.ainvoke(messages)
        messages.append(response)
    
    # Final response content
    step_result = {
        "step": current_step_idx + 1,
        "description": current_step["description"],
        "tool_calls": tool_results,
        "result": response.content
    }
    
    # Update results
    new_results = state["execution_results"] + [step_result]
    
    # Update step status
    updated_steps = state["plan_steps"].copy()
    updated_steps[current_step_idx]["status"] = "completed"
    
    return {
        "execution_results": new_results,
        "current_step": current_step_idx + 1,
        "plan_steps": updated_steps,
    }


# ============================================================================
# DIRECT RESPONSE NODE WITH TOOLS
# ============================================================================

async def direct_response_node(state: AgentState) -> dict:
    """
    Handles simple queries with tool access for direct answers.
    """
    llm = ChatAnthropic(model="claude-sonnet-4-20250514", temperature=0.7)
    llm_with_tools = llm.bind_tools(tools)
    
    messages = list(state["messages"])
    
    # First response
    response = await llm_with_tools.ainvoke(messages)
    messages.append(response)
    
    # Handle tool calls
    while response.tool_calls:
        for tool_call in response.tool_calls:
            tool_name = tool_call["name"]
            tool_args = tool_call["args"]
            
            tool_func = next((t for t in tools if t.name == tool_name), None)
            if tool_func:
                result = tool_func.invoke(tool_args)
                messages.append(
                    ToolMessage(
                        content=str(result),
                        tool_call_id=tool_call["id"]
                    )
                )
        
        response = await llm_with_tools.ainvoke(messages)
        messages.append(response)
    
    return {
        "messages": [response],
        "final_answer": response.content
    }


# ============================================================================
# SYNTHESIZER NODE
# ============================================================================

async def synthesizer_node(state: AgentState) -> dict:
    """
    Synthesizes all execution results into a final answer.
    """
    llm = ChatAnthropic(model="claude-sonnet-4-20250514", temperature=0)
    
    user_message = [msg for msg in state["messages"] if isinstance(msg, HumanMessage)][-1]
    
    synthesis_prompt = f"""Synthesize the execution results into a comprehensive final answer.

ORIGINAL REQUEST:
{user_message.content}

PLAN EXECUTED:
{state['plan']}

EXECUTION RESULTS (with tool usage):
{json.dumps(state['execution_results'], indent=2)}

Provide a clear, complete answer to the original request based on all the execution results and tool outputs."""

    response = await llm.invoke([SystemMessage(content=synthesis_prompt)])
    
    return {
        "final_answer": response.content,
        "messages": [AIMessage(content=response.content)]
    }


# ============================================================================
# ROUTING LOGIC
# ============================================================================

async def should_plan(state: AgentState) -> Literal["plan", "direct"]:
    """Determines if the query needs planning or can be answered directly."""
    llm = ChatAnthropic(model="claude-sonnet-4-20250514", temperature=0)
    
    user_message = [msg for msg in state["messages"] if isinstance(msg, HumanMessage)][-1]
    
    routing_prompt = f"""Analyze if this request needs multi-step planning or can be answered directly.

Request: {user_message.content}

Choose PLANNING if:
- Request has multiple parts requiring different tools
- Requires sequential steps with dependencies
- Needs coordination between multiple data sources
- Complex workflow or multi-stage process

Choose DIRECT if:
- Single tool call sufficient
- Simple question (even if needs tools)
- Quick lookup or calculation
- Conversational response

Respond with only: PLANNING or DIRECT"""

    response = await llm.invoke([SystemMessage(content=routing_prompt)])
    
    decision = response.content.strip().upper()
    
    if "PLANNING" in decision:
        return "plan"
    return "direct"


def should_continue_execution(state: AgentState) -> Literal["execute", "synthesize"]:
    """Check if there are more steps to execute."""
    if state["current_step"] < len(state["plan_steps"]):
        return "execute"
    return "synthesize"


# ============================================================================
# GRAPH CONSTRUCTION
# ============================================================================

def create_planning_agent_with_tools():
    """Creates the production-level planning agent graph with tool integration."""
    workflow = StateGraph(AgentState)
    
    # Add nodes
    workflow.add_node("direct", direct_response_node)
    workflow.add_node("planner", planner_node)
    workflow.add_node("executor", executor_node)
    workflow.add_node("synthesizer", synthesizer_node)
    
    # Set entry point with routing
    workflow.set_conditional_entry_point(
        should_plan,
        {
            "plan": "planner",
            "direct": "direct"
        }
    )
    
    # Add edges
    workflow.add_edge("direct", END)
    workflow.add_edge("planner", "executor")
    workflow.add_conditional_edges(
        "executor",
        should_continue_execution,
        {
            "execute": "executor",
            "synthesize": "synthesizer"
        }
    )
    workflow.add_edge("synthesizer", END)
    
    # Add checkpointing
    memory = MemorySaver()
    
    return workflow.compile(checkpointer=memory)


# ============================================================================
# USAGE EXAMPLE
# ============================================================================

async def main():
    """Example usage of the planning agent with tools."""
    
    agent = create_planning_agent_with_tools()
    
    # Example 1: Complex multi-tool query
    print("=" * 80)
    print("COMPLEX QUERY (Planning Mode with Multiple Tools)")
    print("=" * 80)
    
    complex_query = """I need to:
1. Search for recent news about AI regulations
2. Calculate the impact if costs increase by 23%
3. Get the weather in San Francisco
4. Query our database for related records
Help me execute all of this."""
    
    result = await agent.ainvoke(
        {
            "messages": [HumanMessage(content=complex_query)],
            "plan": "",
            "plan_steps": [],
            "current_step": 0,
            "execution_results": [],
            "final_answer": "",
            "mode": "planning",
            "available_tools": [t.name for t in tools]
        },
        config={"configurable": {"thread_id": "conv_1"}}
    )
    
    print("\nFINAL ANSWER:")
    print(result["final_answer"])
    
    # Example 2: Simple query with tool
    print("\n" + "=" * 80)
    print("SIMPLE QUERY (Direct Mode with Tool)")
    print("=" * 80)
    
    simple_query = "What's 125 * 37 + 890?"
    
    result = await agent.ainvoke(
        {
            "messages": [HumanMessage(content=simple_query)],
            "plan": "",
            "plan_steps": [],
            "current_step": 0,
            "execution_results": [],
            "final_answer": "",
            "mode": "direct",
            "available_tools": [t.name for t in tools]
        },
        config={"configurable": {"thread_id": "conv_2"}}
    )
    
    print("\nFINAL ANSWER:")
    print(result["final_answer"])


if __name__ == "__main__":
    import asyncio
    asyncio.run(main())