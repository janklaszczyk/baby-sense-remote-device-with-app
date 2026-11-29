import os
from dataclasses import dataclass
from urllib.parse import quote

from dotenv import load_dotenv


load_dotenv()


@dataclass(frozen=True)
class Settings:
    database_url: str
    ble_name: str = "BabySense"
    ble_uuid: str = "7f510002-1b15-4f4b-9f35-7e7d6a5a0001"
    poll_interval_seconds: float = 1.0
    scan_timeout_seconds: float = 5.0
    reconnect_initial_seconds: float = 2.0
    reconnect_max_seconds: float = 30.0
    tapo_rtsp_url: str = ""
    host: str = "0.0.0.0"
    port: int = 8000

    @classmethod
    def from_env(cls) -> "Settings":
        explicit_rtsp = os.getenv("TAPO_RTSP_URL", "").strip()
        if not explicit_rtsp:
            host = os.getenv("TAPO_RTSP_HOST", "")
            username = os.getenv("TAPO_RTSP_USERNAME", "")
            password = os.getenv("TAPO_RTSP_PASSWORD", "")
            port = os.getenv("TAPO_RTSP_PORT", "554")
            path = os.getenv("TAPO_RTSP_PATH", "stream1").lstrip("/")
            if host and username and password:
                explicit_rtsp = (
                    f"rtsp://{quote(username, safe='')}:{quote(password, safe='')}"
                    f"@{host}:{port}/{path}"
                )

        database_url = os.getenv(
            "BABY_SENSE_DATABASE_URL",
            os.getenv("DATABASE_URL", ""),
        ).strip()
        return cls(
            database_url=database_url,
            ble_name=os.getenv("BABY_SENSE_BLE_NAME", "BabySense"),
            ble_uuid=os.getenv(
                "BABY_SENSE_BLE_UUID",
                "7f510002-1b15-4f4b-9f35-7e7d6a5a0001",
            ),
            poll_interval_seconds=float(
                os.getenv("BABY_SENSE_POLL_INTERVAL_SECONDS", "1")
            ),
            scan_timeout_seconds=float(
                os.getenv("BABY_SENSE_SCAN_TIMEOUT_SECONDS", "5")
            ),
            tapo_rtsp_url=explicit_rtsp,
            host=os.getenv("BABYSENSE_HOST", "0.0.0.0"),
            port=int(os.getenv("BABYSENSE_PORT", "8000")),
        )
