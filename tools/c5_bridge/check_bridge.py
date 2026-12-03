"""Loopback-only integration tests for the exact tunnel handler; never start the WSL listener."""
import shutil
import socket
import subprocess
import tempfile
import unittest
from pathlib import Path
import os

SOURCE = Path(__file__).with_name("TrendFlowBridge.cs")
CONNECT = b"CONNECT chatgpt.com:443 HTTP/1.1\r\nHost: chatgpt.com:443\r\n\r\n"
HARNESS = """
using System;
using System.Net;
using System.Net.Sockets;
class Fixture {
    static int Main(string[] args) {
        var listener = new TcpListener(IPAddress.Loopback, 0);
        listener.Start();
        Console.WriteLine(((IPEndPoint)listener.LocalEndpoint).Port);
        try {TrendFlowBridge.Handle(listener.AcceptTcpClient(), IPAddress.Parse(args[0]), int.Parse(args[1]));}
        catch (Exception) { return 1; }
        finally { listener.Stop(); }
        return 0;
    }
}
"""

def header(sock):
    result = bytearray()
    while not result.endswith(b"\r\n\r\n"):
        byte = sock.recv(1)
        if not byte:
            break
        result.extend(byte)
    return bytes(result)


class TunnelTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.tmp.cleanup)
        path = Path(cls.tmp.name)
        shutil.copyfile(SOURCE, path / SOURCE.name)
        (path / "Fixture.cs").write_text(HARNESS)
        csc = Path(os.environ["WINDIR"]) / "Microsoft.NET/Framework64/v4.0.30319/csc.exe"
        subprocess.run([csc, "/nologo", "/main:Fixture", "/out:Fixture.exe",
                        "Fixture.cs", SOURCE.name], cwd=path, check=True)
        cls.exe = path / "Fixture.exe"

    def start(self, upstream, source="127.0.0.1"):
        p = subprocess.Popen([self.exe, source, str(upstream)], stdout=subprocess.PIPE)
        self.addCleanup(p.stdout.close)
        self.addCleanup(p.wait, 4)
        self.addCleanup(p.kill)
        client = socket.create_connection(("127.0.0.1", int(p.stdout.readline())), timeout=11)
        self.addCleanup(client.close)
        return client

    def test_reject_before_forward(self):
        for payload in [b"GET / HTTP/1.1\r\n\r\n", CONNECT.replace(b":443", b":80"),
                        CONNECT.replace(b"chatgpt.com", b"example.invalid"),
                        CONNECT[:-2] + b"Proxy-Authorization: fixture\r\n\r\n"]:
            with self.subTest(payload=payload):
                c = self.start(1)
                c.sendall(payload)
                self.assertIn(b"403", header(c))

    def test_source_mismatch(self):
        self.assertEqual(self.start(1, "127.0.0.2").recv(1), b"")

    def test_idle_header_timeout(self):
        self.assertEqual(self.start(1).recv(1), b"")

    def test_tunnel_and_upstream_failure(self):
        for ok in (True, False):
            with self.subTest(ok=ok), socket.socket() as listener:
                listener.bind(("127.0.0.1", 0))
                listener.listen(1)
                c = self.start(listener.getsockname()[1])
                c.sendall(CONNECT[:-2] + b"User-Agent: test\r\n\r\n")
                listener.settimeout(4)
                with listener.accept()[0] as upstream:
                    upstream.settimeout(4)
                    self.assertEqual(header(upstream), CONNECT)
                    upstream.sendall(b"HTTP/1.1 " + (b"200 OK" if ok else b"407 Stop") + b"\r\n\r\n")
                    self.assertIn(b"200" if ok else b"502", header(c))
                    if ok:
                        c.sendall(b"client")
                        self.assertEqual(upstream.recv(6), b"client")
                        upstream.sendall(b"server")
                        self.assertEqual(c.recv(6), b"server")


if __name__ == "__main__":
    unittest.main()
