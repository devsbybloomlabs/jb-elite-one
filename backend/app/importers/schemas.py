"""Import schemas for client data (client input 2). Column names match templates/import/*.xlsx."""

from dataclasses import dataclass, field

from app.core.money import CURRENCIES
from app.core.org import DEPARTMENTS


@dataclass
class Field:
    name: str
    label: str
    type: str = "str"  # str | int | money | date | email | enum | bool
    required: bool = False
    enum: list[str] | None = None
    ref: tuple[str, str] | None = None  # (collection, field) that must already contain the value
    example: str = ""


@dataclass
class Entity:
    name: str
    label: str
    collection: str
    key: list[str]
    fields: list[Field] = field(default_factory=list)


COMPANY = Field("company_id", "Company", "enum", True, ["JBE-PH", "JBE-TH", "JBE-SG", "JBE-US"], example="JBE-PH")
CUR = Field("currency", "Currency", "enum", True, list(CURRENCIES), example="PHP")

ENTITIES = {e.name: e for e in [
    Entity("customers", "Customers", "customers", ["code"], [
        Field("code", "Customer code", required=True, example="CUS-0001"),
        Field("name", "Customer name", required=True, example="Amkor Technology Philippines"),
        COMPANY,
        Field("country", "Country", "enum", True, ["PH", "TH", "SG", "US", "MY", "VN", "CN", "TW", "JP", "KR", "OTHER"], example="PH"),
        Field("industry", "Industry", example="OSAT"),
        Field("address", "Address", example="KM 22 East Service Rd, Muntinlupa"),
        Field("payment_terms_days", "Payment terms (days)", "int", example="30"),
        Field("credit_limit", "Credit limit", "money", example="5000000"),
        CUR,
        Field("account_owner_email", "Account owner email", "email", example="sales1@jbelite.demo"),
    ]),
    Entity("contacts", "Customer contacts", "contacts", ["email"], [
        Field("customer_code", "Customer code", required=True, ref=("customers", "code"), example="CUS-0001"),
        Field("name", "Full name", required=True, example="Maria Santos"),
        Field("email", "Email", "email", True, example="maria.santos@example.com"),
        Field("phone", "Phone", example="+63 917 000 0000"),
        Field("title", "Job title", example="Equipment Engineering Manager"),
        Field("is_primary", "Primary contact", "bool", example="yes"),
        COMPANY,
    ]),
    Entity("equipment", "Installed equipment", "installed_equipment", ["serial_no"], [
        Field("serial_no", "Serial number", required=True, example="TH-5800-00123"),
        Field("customer_code", "Customer code", required=True, ref=("customers", "code"), example="CUS-0001"),
        Field("model", "Model", required=True, example="Test Handler TH-5800"),
        Field("manufacturer", "Manufacturer", example="Cohu"),
        Field("install_date", "Install date", "date", example="2023-05-14"),
        Field("warranty_end", "Warranty end", "date", example="2026-05-14"),
        Field("site", "Site / line", example="Building 2, Line 4"),
        COMPANY,
    ]),
    Entity("suppliers", "Suppliers", "suppliers", ["code"], [
        Field("code", "Supplier code", required=True, example="SUP-0001"),
        Field("name", "Supplier name", required=True, example="Precision Parts Co."),
        Field("country", "Country", required=True, example="US"),
        Field("email", "Email", "email", example="orders@precisionparts.example"),
        Field("lead_time_days", "Standard lead time (days)", "int", example="45"),
        CUR,
        COMPANY,
    ]),
    Entity("inventory", "Inventory", "inventory_items", ["sku", "location"], [
        Field("sku", "SKU / part number", required=True, example="KIT-CHG-0457"),
        Field("description", "Description", required=True, example="Change kit, QFN 5x5"),
        Field("location", "Warehouse / location", required=True, example="MNL-WH1"),
        Field("qty_on_hand", "Qty on hand", "int", True, example="12"),
        Field("reorder_point", "Reorder point", "int", example="4"),
        Field("unit_cost", "Unit cost", "money", example="1250.00"),
        CUR,
        COMPANY,
    ]),
    Entity("price_lists", "Price lists", "price_list_items", ["sku", "currency", "company_id"], [
        Field("sku", "SKU / part number", required=True, example="KIT-CHG-0457"),
        Field("unit_price", "Unit price", "money", True, example="1890.00"),
        CUR,
        Field("valid_from", "Valid from", "date", example="2026-01-01"),
        Field("supplier_code", "Supplier code", example="SUP-0001"),
        COMPANY,
    ]),
    Entity("employees", "Employees", "employees", ["employee_no"], [
        Field("employee_no", "Employee number", required=True, example="EMP-0001"),
        Field("name", "Full name", required=True, example="Juan Dela Cruz"),
        Field("email", "Work email", "email", True, example="juan.delacruz@jbelite.demo"),
        Field("department", "Department", "enum", True, DEPARTMENTS, example="Logistics"),
        Field("position", "Position", example="Logistics Coordinator"),
        Field("hire_date", "Hire date", "date", example="2021-03-01"),
        Field("manager_employee_no", "Manager employee number", example="EMP-0000"),
        COMPANY,
    ]),
]}
