import threading
import time
from abc import ABC, abstractmethod
from typing import List, Dict, Optional
from enum import Enum

# ==========================================
# 1. SINGLETON PATTERN & THREAD SAFETY
# ==========================================
class Logger:
    """
    Singleton Logger to demonstrate thread safety and global access.
    """
    _instance = None
    _lock = threading.RLock()

    def __new__(cls):
        if cls._instance is None:
            with cls._lock:
                if cls._instance is None:
                    cls._instance = super(Logger, cls).__new__(cls)
                    cls._instance.log_file = []
        return cls._instance

    def log(self, message: str):
        timestamp = time.strftime("%H:%M:%S")
        entry = f"[{timestamp}] {message}"
        # Simulating thread-safe write
        with self._lock:
            self.log_file.append(entry)
            print(entry)

# ==========================================
# 2. STRATEGY PATTERN (Behavioral)
# ==========================================
class RouteStrategy(ABC):
    """
    Strategy Interface for routing algorithms.
    """
    @abstractmethod
    def calculate_route(self, source: str, destination: str) -> str:
        pass

class FastestRoute(RouteStrategy):
    def calculate_route(self, source: str, destination: str) -> str:
        return f"Calculated FASTEST route from {source} to {destination}"

class CheapestRoute(RouteStrategy):
    def calculate_route(self, source: str, destination: str) -> str:
        return f"Calculated CHEAPEST route from {source} to {destination}"

# ==========================================
# 3. INTERFACE SEGREGATION PRINCIPLE (ISP)
# ==========================================
class IFuelable(ABC):
    @abstractmethod
    def refuel(self): pass

class IFlyable(ABC):
    @abstractmethod
    def fly(self): pass

# ==========================================
# 4. FACTORY PATTERN & OPEN/CLOSED PRINCIPLE
# ==========================================
class Vehicle(ABC):
    """
    Abstract Base Class for vehicles.
    Demonstrates Abstraction.
    """
    def __init__(self, vehicle_id: str, capacity: int):
        self._vehicle_id = vehicle_id  # Encapsulation (protected)
        self.capacity = capacity

    @abstractmethod
    def deliver(self, package_id: str):
        pass

class Truck(Vehicle, IFuelable):
    def deliver(self, package_id: str):
        Logger().log(f"Truck {self._vehicle_id} delivering package {package_id} via road.")

    def refuel(self):
        Logger().log(f"Truck {self._vehicle_id} is refueling with Diesel.")

class Drone(Vehicle, IFlyable):
    def deliver(self, package_id: str):
        Logger().log(f"Drone {self._vehicle_id} delivering package {package_id} via air.")

    def fly(self):
        Logger().log(f"Drone {self._vehicle_id} taking off.")

class VehicleFactory:
    """
    Factory to create vehicle instances.
    """
    @staticmethod
    def get_vehicle(v_type: str, v_id: str) -> Vehicle:
        if v_type == "truck":
            return Truck(v_id, 1000)
        elif v_type == "drone":
            return Drone(v_id, 10)
        raise ValueError("Unknown vehicle type")

# ==========================================
# 5. OBSERVER PATTERN (Behavioral)
# ==========================================
class Observer(ABC):
    @abstractmethod
    def update(self, order_id: str, status: str):
        pass

class CustomerNotification(Observer):
    def update(self, order_id: str, status: str):
        Logger().log(f"NOTIFICATION: Customer alerted - Order {order_id} is now {status}")

class AnalyticsService(Observer):
    def update(self, order_id: str, status: str):
        Logger().log(f"ANALYTICS: logged status change for {order_id} -> {status}")

# ==========================================
# 6. DECORATOR PATTERN (Structural)
# ==========================================
class IPackage(ABC):
    @abstractmethod
    def get_cost(self) -> float: pass

    @abstractmethod
    def get_description(self) -> str: pass

class BasicPackage(IPackage):
    def get_cost(self) -> float:
        return 50.0

    def get_description(self) -> str:
        return "Basic Delivery"

class PackageDecorator(IPackage):
    def __init__(self, wrapped_package: IPackage):
        self._wrapped_package = wrapped_package

class InsuranceDecorator(PackageDecorator):
    def get_cost(self) -> float:
        return self._wrapped_package.get_cost() + 20.0

    def get_description(self) -> str:
        return self._wrapped_package.get_description() + " + Insurance"

class PriorityDecorator(PackageDecorator):
    def get_cost(self) -> float:
        return self._wrapped_package.get_cost() * 1.5

    def get_description(self) -> str:
        return self._wrapped_package.get_description() + " + Priority Handling"

# ==========================================
# 7. ADAPTER PATTERN (Structural)
# ==========================================
class LegacyTrackingSystem:
    """Old system that uses XML or different method signatures."""
    def check_legacy_status_xml(self, tracking_xml: str):
        # Imagine this parses XML
        return f"Legacy Status: In Transit (parsed from {tracking_xml})"

class ModernTrackingAdapter:
    """Adapts LegacySystem to a common interface."""
    def __init__(self, legacy_system: LegacyTrackingSystem):
        self.legacy_system = legacy_system

    def get_status(self, tracking_id: str) -> str:
        # Adapts simple ID to the XML format expected by legacy
        xml_sim = f"<id>{tracking_id}</id>"
        return self.legacy_system.check_legacy_status_xml(xml_sim)

# ==========================================
# 8. COMMAND PATTERN (Behavioral)
# ==========================================
class Command(ABC):
    @abstractmethod
    def execute(self): pass
    @abstractmethod
    def undo(self): pass

class Order:
    def __init__(self, order_id: str):
        self.id = order_id
        self.status = "Created"
        self._observers: List[Observer] = []

    def attach(self, observer: Observer):
        self._observers.append(observer)

    def set_status(self, status: str):
        self.status = status
        self.notify_observers()

    def notify_observers(self):
        for observer in self._observers:
            observer.update(self.id, self.status)

class PlaceOrderCommand(Command):
    """
    Encapsulates the action of placing an order.
    """
    def __init__(self, order: Order, vehicle: Vehicle, destination: str):
        self.order = order
        self.vehicle = vehicle
        self.destination = destination

    def execute(self):
        Logger().log(f"Executing Order {self.order.id}...")
        self.order.set_status("Shipped")
        self.vehicle.deliver(self.order.id)

    def undo(self):
        Logger().log(f"Undoing Order {self.order.id}...")
        self.order.set_status("Cancelled")

# ==========================================
# 9. DEPENDENCY INVERSION (DIP) & MAIN LOGIC
# ==========================================
class LogisticsManager:
    """
    High-level module depending on abstractions (RouteStrategy), not concretions.
    """
    def __init__(self, route_strategy: RouteStrategy):
        self.route_strategy = route_strategy
        self.orders: List[Command] = []

    def process_delivery(self, source: str, destination: str):
        # Using the Strategy
        route_info = self.route_strategy.calculate_route(source, destination)
        Logger().log(route_info)

    def add_command(self, command: Command):
        self.orders.append(command)
        command.execute()

    def cancel_last_order(self):
        if self.orders:
            cmd = self.orders.pop()
            cmd.undo()

# ==========================================
# CLIENT CODE / DRIVER
# ==========================================
if __name__ == "__main__":
    # 1. Setup Singleton Logger
    logger = Logger()
    logger.log("SYSTEM INITIALIZING...")

    # 2. Setup Logistics with Strategy (Cheapest)
    logistics = LogisticsManager(CheapestRoute())
    logistics.process_delivery("New York", "Boston")

    # 3. Dynamic Strategy Change
    logistics.route_strategy = FastestRoute()
    logistics.process_delivery("New York", "Boston")

    # 4. Decorator: Create a package with Insurance and Priority
    package = BasicPackage()
    package = InsuranceDecorator(package)
    package = PriorityDecorator(package)
    logger.log(f"Package Details: {package.get_description()} | Cost: ${package.get_cost()}")

    # 5. Factory: Create Vehicle
    truck = VehicleFactory.get_vehicle("truck", "TRK-99")

    # 6. Observer: Create Order and attach observers
    order = Order("ORD-101")
    order.attach(CustomerNotification())
    order.attach(AnalyticsService())

    # 7. Command: Execute delivery
    cmd = PlaceOrderCommand(order, truck, "Boston")
    logistics.add_command(cmd)

    # 8. Adapter: Check status via legacy system
    legacy = LegacyTrackingSystem()
    adapter = ModernTrackingAdapter(legacy)
    status = adapter.get_status("ORD-101")
    logger.log(status)

    # 9. Command: Undo (Cancel)
    logistics.cancel_last_order()

    logger.log("SYSTEM SHUTDOWN")