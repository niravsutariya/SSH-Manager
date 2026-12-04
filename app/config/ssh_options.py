
def option(category, type, description, notes="", default=None, values=None,
           min=None, max=None, advanced=False, repeatable=False):
    result = {
        "category": category,
        "type": type,
        "default": default,
        "description": description,
        "notes": notes,
        "advanced": advanced,
        "repeatable": repeatable,
    }

    if values is not None:
        result["values"] = values
    if min is not None:
        result["min"] = min
    if max is not None:
        result["max"] = max

    return result


SSH_OPTIONS = {
    # ---------------------------------------------------------
    # CONNECTION
    # ---------------------------------------------------------

    "AddressFamily": option(
        "connection", "select",
        "Address family used for the connection.",
        "Use inet for IPv4-only or inet6 for IPv6-only.",
        "any", ["any", "inet", "inet6"]
    ),

    "BindAddress": option(
        "connection", "string",
        "Local source IP address used for outgoing connections.",
        "Useful on machines with multiple network interfaces."
    ),

    "BindInterface": option(
        "connection", "string",
        "Local network interface used for outgoing connections.",
        "Platform support may vary.", advanced=True
    ),

    "ConnectTimeout": option(
        "connection", "duration",
        "Maximum time allowed for connection establishment and initial handshake.",
        "Measured in seconds.",
        None, min=1
    ),

    "ConnectionAttempts": option(
        "connection", "integer",
        "Number of connection attempts before giving up.",
        "One attempt per second.",
        1, min=1
    ),

    "IPQoS": option(
        "connection", "string",
        "IP quality-of-service values for interactive and non-interactive traffic.",
        "Supports values such as lowdelay, throughput, reliability, af21 and cs1.",
        None, advanced=True
    ),

    "Port": option(
        "connection", "integer",
        "Remote SSH server port.",
        "Standard SSH port is 22.",
        22, min=1, max=65535
    ),

    "TCPKeepAlive": option(
        "connection", "boolean",
        "Enable TCP keepalive messages.",
        "For encrypted SSH-level monitoring, use ServerAliveInterval.",
        "yes", ["yes", "no"]
    ),

    "ServerAliveInterval": option(
        "connection", "integer",
        "Seconds of inactivity before sending an encrypted keepalive.",
        "Zero disables server-alive messages.",
        0, min=0
    ),

    "ServerAliveCountMax": option(
        "connection", "integer",
        "Maximum unanswered server-alive messages before disconnecting.",
        "Used together with ServerAliveInterval.",
        3, min=1
    ),

    "ConnectionAttempts": option(
        "connection", "integer",
        "Number of connection attempts.",
        "Useful for unreliable networks.",
        1, min=1
    ),

    "CanonicalDomains": option(
        "connection", "list",
        "Domain suffixes used for hostname canonicalization.",
        "Only used when CanonicalizeHostname is enabled.",
        None, repeatable=True
    ),

    "CanonicalizeFallbackLocal": option(
        "connection", "boolean",
        "Allow local hostname resolution when canonicalization fails.",
        "Disable to fail when canonicalization cannot find a matching domain.",
        "yes", ["yes", "no"], advanced=True
    ),

    "CanonicalizeHostname": option(
        "connection", "select",
        "Control automatic hostname canonicalization.",
        "always also canonicalizes proxied connections.",
        "no", ["no", "yes", "always"], advanced=True
    ),

    "CanonicalizeMaxDots": option(
        "connection", "integer",
        "Maximum dots allowed in a hostname before canonicalization is skipped.",
        "Default is 1.",
        1, min=0, advanced=True
    ),

    "CanonicalizePermittedCNAMEs": option(
        "connection", "list",
        "Permitted DNS CNAME mappings during canonicalization.",
        "Uses source-domain and destination-domain patterns.",
        None, advanced=True, repeatable=True
    ),

    "Hostname": option(
        "connection", "string",
        "Actual hostname or IP address of the SSH server.",
        "Useful for defining SSH aliases."
    ),

    "Host": option(
        "connection", "special",
        "Defines a host pattern that scopes subsequent configuration directives.",
        "Supports wildcards and negated patterns. Structural directive.",
        advanced=False
    ),

    "Match": option(
        "connection", "special",
        "Applies configuration conditionally based on connection attributes.",
        "Supports conditions such as user, host, localuser and exec.",
        advanced=True
    ),

    # ---------------------------------------------------------
    # AUTHENTICATION
    # ---------------------------------------------------------

    "AddKeysToAgent": option(
        "authentication", "select",
        "Automatically add loaded private keys to ssh-agent.",
        "Can also specify a key lifetime.",
        "no", ["no", "yes", "confirm", "ask"], advanced=False
    ),

    "BatchMode": option(
        "authentication", "boolean",
        "Disable interactive prompts during authentication.",
        "Recommended for automated deployments and CI/CD.",
        "no", ["yes", "no"]
    ),

    "CertificateFile": option(
        "authentication", "file",
        "Specify an SSH certificate for public-key authentication.",
        "Can be specified multiple times.",
        None, repeatable=True
    ),

    "GSSAPIAuthentication": option(
        "authentication", "boolean",
        "Enable GSSAPI-based authentication.",
        "Typically used with Kerberos environments.",
        "no", ["yes", "no"], advanced=True
    ),

    "GSSAPIDelegateCredentials": option(
        "authentication", "boolean",
        "Forward GSSAPI credentials to the remote server.",
        "Only relevant when GSSAPI authentication is enabled.",
        "no", ["yes", "no"], advanced=True
    ),

    "HostbasedAuthentication": option(
        "authentication", "boolean",
        "Enable host-based authentication.",
        "Requires server-side support and configuration.",
        "no", ["yes", "no"], advanced=True
    ),

    "HostbasedAcceptedAlgorithms": option(
        "authentication", "list",
        "Accepted signature algorithms for host-based authentication.",
        "Supports algorithm patterns and modifiers.",
        None, advanced=True
    ),

    "IdentitiesOnly": option(
        "authentication", "boolean",
        "Use only explicitly configured identity files.",
        "Useful when ssh-agent contains many keys.",
        "no", ["yes", "no"]
    ),

    "IdentityAgent": option(
        "authentication", "string",
        "Path to the SSH authentication agent socket.",
        "Overrides SSH_AUTH_SOCK. Supports none."
    ),

    "IdentityFile": option(
        "authentication", "file",
        "Private or public identity file used for authentication.",
        "Multiple identity files are supported.",
        None, repeatable=True
    ),

    "KbdInteractiveAuthentication": option(
        "authentication", "boolean",
        "Enable keyboard-interactive authentication.",
        "May be used for PAM and OTP authentication.",
        "yes", ["yes", "no"]
    ),

    "KbdInteractiveDevices": option(
        "authentication", "list",
        "Specify keyboard-interactive authentication devices.",
        "For example, pam.",
        None, advanced=True
    ),

    "NumberOfPasswordPrompts": option(
        "authentication", "integer",
        "Maximum password prompts before authentication fails.",
        "Default is 3.",
        3, min=0
    ),

    "PasswordAuthentication": option(
        "authentication", "boolean",
        "Allow password-based authentication.",
        "Disable when using key-only authentication.",
        "yes", ["yes", "no"]
    ),

    "PKCS11Provider": option(
        "authentication", "file",
        "PKCS#11 provider library used to access hardware tokens.",
        "Use none to disable the provider.",
        "none", advanced=True
    ),

    "PreferredAuthentications": option(
        "authentication", "list",
        "Authentication methods tried and their preference order.",
        "Examples: publickey,password,keyboard-interactive.",
        None
    ),

    "PubkeyAuthentication": option(
        "authentication", "select",
        "Enable public-key authentication.",
        "unbound and host-bound control agent forwarding extensions.",
        "yes", ["yes", "no", "unbound", "host-bound"]
    ),

    "PubkeyAcceptedAlgorithms": option(
        "security", "list",
        "Signature algorithms accepted for public-key authentication.",
        "Use ssh -Q PubkeyAcceptedAlgorithms to inspect support.",
        None, advanced=True
    ),

    "CASignatureAlgorithms": option(
        "security", "list",
        "Accepted signature algorithms for certificate authorities.",
        "Use ssh -Q CASignatureAlgorithms to inspect support.",
        None, advanced=True
    ),

    "RequiredRSASize": option(
        "security", "integer",
        "Minimum RSA key size accepted by the client.",
        "Default is 1024 bits. The minimum can only be increased.",
        1024, min=1024, advanced=True
    ),

    "SecurityKeyProvider": option(
        "authentication", "file",
        "Provider library for FIDO authenticator-hosted keys.",
        "Platform and build dependent.", advanced=True
    ),

    # ---------------------------------------------------------
    # HOST KEY SECURITY
    # ---------------------------------------------------------

    "CheckHostIP": option(
        "security", "boolean",
        "Check the remote server IP address against known host keys.",
        "Can help detect address-based host-key changes.",
        "yes", ["yes", "no"]
    ),

    "GlobalKnownHostsFile": option(
        "security", "file",
        "System-wide known-hosts files.",
        "Multiple files may be specified.",
        "/etc/ssh/ssh_known_hosts", repeatable=True
    ),

    "HashKnownHosts": option(
        "security", "boolean",
        "Hash hostnames in known_hosts files.",
        "Provides additional privacy for stored hostnames.",
        "no", ["yes", "no"]
    ),

    "HostKeyAlias": option(
        "security", "string",
        "Alternative hostname used when looking up and saving host keys.",
        "Useful with tunnels and multiple aliases."
    ),

    "HostKeyAlgorithms": option(
        "security", "list",
        "Host-key signature algorithms preferred by the client.",
        "Use ssh -Q HostKeyAlgorithms for supported algorithms.",
        None, advanced=True
    ),

    "KnownHostsCommand": option(
        "security", "command",
        "Command that provides additional known-hosts entries.",
        "Command output must use known_hosts format.",
        None, advanced=True
    ),

    "NoHostAuthenticationForLocalhost": option(
        "security", "boolean",
        "Disable host authentication for localhost connections.",
        "Not recommended for general use.",
        "no", ["yes", "no"], advanced=True
    ),

    "StrictHostKeyChecking": option(
        "security", "select",
        "Control how unknown and changed host keys are handled.",
        "accept-new accepts new keys but rejects changed keys. Avoid no.",
        "ask", ["yes", "no", "ask", "accept-new"]
    ),

    "UpdateHostKeys": option(
        "security", "select",
        "Accept additional host keys sent by an authenticated server.",
        "Helps migrate host keys without manual known_hosts changes.",
        "yes", ["yes", "no", "ask"]
    ),

    "UserKnownHostsFile": option(
        "security", "file",
        "User known-hosts file locations.",
        "Multiple files are supported. Use none to disable.",
        "~/.ssh/known_hosts", repeatable=True
    ),

    "VerifyHostKeyDNS": option(
        "security", "boolean",
        "Verify host keys using SSHFP DNS records.",
        "Requires appropriate DNSSEC validation.",
        "no", ["yes", "no"]
    ),

    "FingerprintHash": option(
        "security", "select",
        "Hash algorithm used when displaying host-key fingerprints.",
        "SHA256 is recommended.",
        "sha256", ["sha256", "md5"]
    ),

    "VisualHostKey": option(
        "security", "boolean",
        "Display an ASCII representation of the server host-key fingerprint.",
        "Useful for visually comparing fingerprints.",
        "no", ["yes", "no"]
    ),

    "RevokedHostKeys": option(
        "security", "file",
        "File containing revoked host public keys or a KRL.",
        "An unreadable configured file causes host authentication to fail.",
        None, advanced=True
    ),

    # ---------------------------------------------------------
    # ENCRYPTION AND CRYPTOGRAPHY
    # ---------------------------------------------------------

    "Ciphers": option(
        "security", "list",
        "Allowed symmetric encryption algorithms.",
        "Use ssh -Q cipher to inspect available algorithms.",
        None, advanced=True
    ),

    "KexAlgorithms": option(
        "security", "list",
        "Key exchange algorithms used to establish session keys.",
        "Use ssh -Q kex to inspect available algorithms.",
        None, advanced=True
    ),

    "MACs": option(
        "security", "list",
        "Message authentication algorithms used for data integrity.",
        "Use ssh -Q mac to inspect available algorithms.",
        None, advanced=True
    ),

    "RekeyLimit": option(
        "security", "string",
        "Maximum data transferred before session key renegotiation.",
        "Supports byte sizes such as 1G and an optional time interval.",
        None, advanced=True
    ),

    # ---------------------------------------------------------
    # CONNECTION MANAGEMENT
    # ---------------------------------------------------------

    "ControlMaster": option(
        "connection", "select",
        "Enable SSH connection sharing and multiplexing.",
        "auto and autoask enable opportunistic multiplexing.",
        "no", ["no", "yes", "ask", "auto", "autoask"], advanced=True
    ),

    "ControlPath": option(
        "connection", "string",
        "Unix socket path used for SSH connection sharing.",
        "Use unique tokens such as %h, %p and %r.",
        None, advanced=True
    ),

    "ControlPersist": option(
        "connection", "string",
        "Keep a master connection alive after the initial session closes.",
        "Supports yes, no or a time interval.",
        "no", advanced=True
    ),

    "ForkAfterAuthentication": option(
        "connection", "boolean",
        "Fork SSH into the background after authentication.",
        "Usually used with ExitOnForwardFailure.",
        "no", ["yes", "no"], advanced=True
    ),

    "StdinNull": option(
        "connection", "boolean",
        "Redirect standard input from /dev/null.",
        "Useful for background SSH processes.",
        "no", ["yes", "no"], advanced=True
    ),

    "ExitOnForwardFailure": option(
        "connection", "boolean",
        "Terminate SSH if requested port forwarding cannot be established.",
        "Recommended for automated tunnel creation.",
        "no", ["yes", "no"]
    ),

    "ConnectionAttempts": option(
        "connection", "integer",
        "Number of connection attempts.",
        "Default is 1.",
        1, min=1
    ),

    # ---------------------------------------------------------
    # PORT FORWARDING AND TUNNELS
    # ---------------------------------------------------------

    "LocalForward": option(
        "forwarding", "forward",
        "Forward a local TCP port or Unix socket to a remote destination.",
        "Syntax: [bind_address:]port:host:hostport. Repeatable.",
        None, repeatable=True
    ),

    "RemoteForward": option(
        "forwarding", "forward",
        "Forward a remote TCP port or Unix socket to a local destination.",
        "Can also create a remote SOCKS proxy. Repeatable.",
        None, repeatable=True
    ),

    "DynamicForward": option(
        "forwarding", "forward",
        "Create a local SOCKS4/5 proxy.",
        "Syntax: [bind_address:]port. Repeatable.",
        None, repeatable=True
    ),

    "ClearAllForwardings": option(
        "forwarding", "boolean",
        "Remove all previously configured port forwarding rules.",
        "Useful when overriding inherited configuration.",
        "no", ["yes", "no"]
    ),

    "GatewayPorts": option(
        "forwarding", "select",
        "Control whether remote forwarded ports bind to non-loopback addresses.",
        "This is a client request subject to server-side policy.",
        "no", ["no", "yes", "clientspecified"], advanced=True
    ),

    "PermitRemoteOpen": option(
        "forwarding", "list",
        "Restrict destinations accessible through remote SOCKS forwarding.",
        "Supports host:port entries, any and none.",
        None, advanced=True
    ),

    "StreamLocalBindMask": option(
        "forwarding", "string",
        "Set permissions for newly created Unix-domain forwarding sockets.",
        "Specified as an octal mode.",
        "0177", advanced=True
    ),

    "StreamLocalBindUnlink": option(
        "forwarding", "boolean",
        "Remove an existing Unix-domain socket before binding.",
        "Useful when reconnecting to stale forwarding sockets.",
        "no", ["yes", "no"], advanced=True
    ),

    "Tunnel": option(
        "forwarding", "select",
        "Request tun device forwarding.",
        "yes is equivalent to point-to-point.",
        "no", ["yes", "no", "point-to-point", "ethernet"], advanced=True
    ),

    "TunnelDevice": option(
        "forwarding", "string",
        "Specify local and remote tunnel device identifiers.",
        "Syntax: local_tun[:remote_tun].",
        "any:any", advanced=True
    ),

    # ---------------------------------------------------------
    # PROXY AND JUMP HOSTS
    # ---------------------------------------------------------

    "ProxyCommand": option(
        "proxy", "command",
        "Command used to establish a connection to the SSH server.",
        "Use none to disable. Commonly used with netcat.",
        None, advanced=True
    ),

    "ProxyJump": option(
        "proxy", "list",
        "Connect through one or more intermediate SSH jump hosts.",
        "Supports user@host:port and comma-separated jump hosts.",
        None, advanced=True
    ),

    "ProxyUseFdpass": option(
        "proxy", "boolean",
        "Pass an established connection file descriptor from ProxyCommand.",
        "Requires a compatible ProxyCommand implementation.",
        "no", ["yes", "no"], advanced=True
    ),

    # ---------------------------------------------------------
    # AGENT AND DISPLAY FORWARDING
    # ---------------------------------------------------------

    "ForwardAgent": option(
        "forwarding", "boolean",
        "Forward the local SSH authentication agent.",
        "Avoid enabling on untrusted servers.",
        "no", ["yes", "no"]
    ),

    "ForwardX11": option(
        "forwarding", "boolean",
        "Enable X11 graphical application forwarding.",
        "Requires an X11 server and remote support.",
        "no", ["yes", "no"]
    ),

    "ForwardX11Timeout": option(
        "forwarding", "duration",
        "Maximum lifetime of untrusted X11 forwarding.",
        "Uses a time interval.",
        "20m", advanced=True
    ),

    "ForwardX11Trusted": option(
        "forwarding", "boolean",
        "Enable trusted X11 forwarding.",
        "Trusted forwarding grants greater access to the local X server.",
        "no", ["yes", "no"], advanced=True
    ),

    "XAuthLocation": option(
        "forwarding", "file",
        "Path to the xauth executable.",
        "Default commonly depends on the operating system.",
        "/usr/X11R6/bin/xauth", advanced=True
    ),

    # ---------------------------------------------------------
    # SESSION AND TERMINAL
    # ---------------------------------------------------------

    "RequestTTY": option(
        "session", "select",
        "Control whether a pseudo-terminal is requested.",
        "force always requests a terminal; auto requests one for login sessions.",
        "auto", ["no", "yes", "force", "auto"]
    ),

    "SessionType": option(
        "session", "select",
        "Specify the requested session type.",
        "none is useful for forwarding-only connections.",
        "default", ["default", "none", "subsystem"], advanced=True
    ),

    "RemoteCommand": option(
        "session", "command",
        "Execute a command on the remote server after connecting.",
        "Cannot be combined with a command supplied on the ssh command line.",
        None
    ),

    "LocalCommand": option(
        "session", "command",
        "Execute a local command after successfully connecting.",
        "Requires PermitLocalCommand yes.",
        None, advanced=True
    ),

    "PermitLocalCommand": option(
        "session", "boolean",
        "Allow LocalCommand execution and local escape commands.",
        "Disabled by default.",
        "no", ["yes", "no"], advanced=True
    ),

    "EscapeChar": option(
        "session", "string",
        "Character used for SSH escape sequences.",
        "Use none to disable escape processing.",
        "~", advanced=True
    ),

    "EnableEscapeCommandline": option(
        "session", "boolean",
        "Enable the SSH escape command-line feature.",
        "Advanced interactive-session setting.",
        "no", ["yes", "no"], advanced=True
    ),

    # ---------------------------------------------------------
    # ENVIRONMENT AND CLIENT BEHAVIOR
    # ---------------------------------------------------------

    "Compression": option(
        "connection", "boolean",
        "Enable compression for SSH traffic.",
        "Can increase CPU usage and may have security implications.",
        "no", ["yes", "no"]
    ),

    "SendEnv": option(
        "environment", "list",
        "Send matching local environment variables to the server.",
        "The server must permit the variables. Repeatable.",
        None, repeatable=True
    ),

    "SetEnv": option(
        "environment", "list",
        "Set environment variables for the remote session.",
        "Syntax: NAME=value. Repeatable.",
        None, repeatable=True
    ),

    "LogLevel": option(
        "logging", "select",
        "Set the verbosity of SSH client logging.",
        "ERROR and QUIET suppress informational output.",
        "INFO",
        ["QUIET", "FATAL", "ERROR", "INFO", "VERBOSE",
         "DEBUG", "DEBUG1", "DEBUG2", "DEBUG3"]
    ),

    "IgnoreUnknown": option(
        "advanced", "list",
        "Ignore unrecognized configuration options.",
        "Useful for configurations shared across different OpenSSH versions.",
        None, advanced=True
    ),

    "EnableSSHKeysign": option(
        "authentication", "boolean",
        "Enable the ssh-keysign helper for host-based authentication.",
        "Primarily relevant to host-based authentication.",
        "no", ["yes", "no"], advanced=True
    ),

    "VersionAddendum": option(
        "advanced", "string",
        "Additional text appended to the client SSH version banner.",
        "Use none to disable the addendum.",
        "none", advanced=True
    ),

    "ObscureKeystrokeTiming": option(
        "security", "string",
        "Obscure interactive keystroke timing from passive observers.",
        "Supports yes, no and interval:milliseconds.",
        "yes", advanced=True
    ),

    "WarnWeakCrypto": option(
        "security", "string",
        "Control warnings about weak or non-recommended cryptography.",
        "Current OpenSSH versions support yes, no and warning-specific controls.",
        "yes", advanced=True
    ),

    # ---------------------------------------------------------
    # STRUCTURAL / CONFIGURATION FILE OPTIONS
    # ---------------------------------------------------------

    "Include": option(
        "advanced", "file",
        "Include other SSH configuration files.",
        "Supports multiple paths and glob patterns.",
        None, repeatable=True
    ),

    "Tag": option(
        "advanced", "string",
        "Assign a configuration tag for use with Match tagged.",
        "Structural directive.",
        None, advanced=True
    ),

    "RefuseConnection": option(
        "advanced", "string",
        "Refuse a connection with a custom error message.",
        "Useful for configuration-based connection restrictions.",
        None, advanced=True
    ),

    # ---------------------------------------------------------
    # ADDITIONAL MODERN OPENSSH OPTIONS
    # ---------------------------------------------------------

    "RevokedHostKeys": option(
        "security", "file",
        "Specify revoked host keys or a key revocation list.",
        "Unreadable files cause host authentication to fail.",
        None, advanced=True
    ),

    "SecurityKeyProvider": option(
        "authentication", "file",
        "Select a FIDO security key provider.",
        "Depends on the OpenSSH build and platform.",
        None, advanced=True
    ),
}

# Client additions and platform-specific options. Defaults are suggestions only.
SSH_OPTIONS.update({
    'ChannelTimeout': option('connection', 'string', 'Close inactive SSH channels after a specified interval.',
        'Use type=interval pairs, for example session=5m. Requires a supporting OpenSSH version.'),
    'LogVerbose': option('logging', 'string', 'Enable detailed logging for selected source locations.',
        'Use source-file:function:line patterns. Intended for troubleshooting.'),
    'NoHostAuthenticationForProxyCommand': option('security', 'boolean',
        'Platform-specific host authentication control for proxy commands.',
        'Not a portable OpenSSH option. Verify support with Validate Config before connecting.',
        values=['yes', 'no'], advanced=True),
    'SyslogFacility': option('logging', 'select', 'Select the facility used when SSH logs through syslog.',
        'Relevant when the client is configured to log through syslog.',
        values=['DAEMON', 'USER', 'AUTH', 'LOCAL0', 'LOCAL1', 'LOCAL2', 'LOCAL3', 'LOCAL4', 'LOCAL5', 'LOCAL6', 'LOCAL7']),
    'UseKeychain': option('authentication', 'boolean', 'Use the macOS Keychain for key passphrases.',
        'Apple OpenSSH extension. Other clients, including Windows OpenSSH, may reject it.', values=['yes', 'no']),
})
# These options accept more than two states; they must not use a binary switch.
SSH_OPTIONS['VerifyHostKeyDNS'].update(type='select', values=['yes', 'no', 'ask'])
SSH_OPTIONS['ForwardAgent'].update(type='string', notes='Accepts yes, no, an agent socket path or an environment variable name. Avoid forwarding to untrusted servers.')
SSH_OPTIONS['GatewayPorts'].update(type='boolean', values=['yes', 'no'],
    description='Allow other machines to connect to local forwarded ports.',
    notes='Controls client-side local forwarding bind addresses.')
