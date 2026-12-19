import pytest

from simple_ars_console.tunnelcfg import NamedTunnel, TunnelConfigError, named_tunnel_info


def cfg(tmp_path, service="http://127.0.0.1:8123", tunnel=True, creds=True):
    c = tmp_path / "cred.json"
    c.write_text("{}")
    lines = []
    if tunnel:
        lines.append("tunnel: abc")
    lines.append(f"credentials-file: {tmp_path / ('cred.json' if creds else 'nope.json')}")
    lines += ["ingress:", "  - hostname: vote.example.com", f"    service: {service}", "  - service: http_status:404"]
    p = tmp_path / "config.yml"
    p.write_text("\n".join(lines) + "\n")
    return p


def test_reads_url_and_port(tmp_path):
    p = cfg(tmp_path)
    assert named_tunnel_info(p) == NamedTunnel(str(p), "https://vote.example.com", 8123)


def test_localhost_and_trailing_slash(tmp_path):
    assert named_tunnel_info(cfg(tmp_path, "http://localhost:8000/")).port == 8000


@pytest.mark.parametrize("svc", ["http://192.168.1.5:8000", "https://127.0.0.1:8000", "http://127.0.0.1:0",
                                 "http://127.0.0.1:70000"])
def test_other_service_refused(tmp_path, svc):
    with pytest.raises(TunnelConfigError, match="http://127.0.0.1:"):
        named_tunnel_info(cfg(tmp_path, svc))


def test_core_errors_pass_through(tmp_path):
    with pytest.raises(TunnelConfigError, match="`tunnel:`"):
        named_tunnel_info(cfg(tmp_path, tunnel=False))
    with pytest.raises(TunnelConfigError, match="credentials-file"):
        named_tunnel_info(cfg(tmp_path, creds=False))


def test_missing_file(tmp_path):
    with pytest.raises(TunnelConfigError):
        named_tunnel_info(tmp_path / "none.yml")


def test_ingress_not_a_list(tmp_path):
    p = tmp_path / "c.yml"
    p.write_text("tunnel: abc\ningress: 5\n")
    with pytest.raises(TunnelConfigError):
        named_tunnel_info(p)


def test_binary_file_is_a_config_error(tmp_path):
    p = tmp_path / "x.pem"
    p.write_bytes(b"\xff\xfe\x00\x81binary")
    with pytest.raises(TunnelConfigError):
        named_tunnel_info(p)


def test_privileged_port_refused(tmp_path):
    with pytest.raises(TunnelConfigError, match="1024"):
        named_tunnel_info(cfg(tmp_path, "http://127.0.0.1:80"))
