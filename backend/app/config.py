import os
from dataclasses import dataclass, field

@dataclass(frozen=True)
class Settings:
    mode: str = "development"
    auth_mode: str = "mock"
    cors_origins: tuple[str, ...] = ()

    foundathyon_audience: str = ""
    foundathyon_issuer: str = ""
    foundathyon_public_key: str = ""

    storage_mode: str = "memory"
    database_url: str = field(default="", repr=False)
    test_database_url: str = field(default="", repr=False)
    demo_seed: bool = False

    def __post_init__(self):
        if self.storage_mode not in ("memory", "postgresql"):
            raise ValueError("Invalid storage mode")
        if self.storage_mode == "postgresql" and not self.database_url:
            raise ValueError("DATABASE_URL is required for PostgreSQL")
        if self.mode == "production" and self.demo_seed:
            raise ValueError("Synthetic demo is forbidden in production")
        if self.mode not in ("development", "test", "production"):
            raise ValueError("Invalid execution mode")
        if self.auth_mode not in ("mock", "external"):
            raise ValueError("Invalid authentication mode")
        if self.mode == "production" and self.auth_mode == "mock":
            raise ValueError("Mock authentication is forbidden in production")
        if "*" in self.cors_origins:
            raise ValueError("CORS origins must be explicit")

def load_settings():
    return Settings(os.getenv("AXO_MODE", "development"), os.getenv("AXO_AUTH_MODE", "mock"), tuple(x.strip() for x in os.getenv("AXO_CORS_ORIGINS", "").split(",") if x.strip()), os.getenv("FOUNDATHYON_AUDIENCE", ""), os.getenv("FOUNDATHYON_ISSUER", ""), os.getenv("FOUNDATHYON_PUBLIC_KEY", "").replace("\\n", "\n"), os.getenv("AXO_STORAGE_MODE", "memory"), os.getenv("DATABASE_URL", ""), os.getenv("TEST_DATABASE_URL", ""), os.getenv("AXO_DEMO_SEED", "false").lower() == "true")
