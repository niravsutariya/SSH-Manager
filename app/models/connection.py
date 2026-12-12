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

    icon: str = ""

    identity_files: list[str] = field(default_factory=list)
    disabled: bool = False
    tags: list[str] = field(default_factory=list)

    def identities(self) -> list[str]:
        return self.identity_files or ([self.identity_file] if self.identity_file else [])

    def to_dict(self) -> dict:
        return asdict(self)
