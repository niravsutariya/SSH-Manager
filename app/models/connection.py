from dataclasses import asdict, dataclass, field


@dataclass
class SSHConnection:
    alias: str
    hostname: str = ""
    username: str = ""
    port: int = 22
    identity_file: str = ""
    group: str = "Ungrouped"
    extra_options: dict[str, list[str]] = field(default_factory=dict)

    def to_dict(self) -> dict:
        return asdict(self)
