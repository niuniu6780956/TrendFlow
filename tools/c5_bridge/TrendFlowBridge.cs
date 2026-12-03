using System;
using System.IO;
using System.Linq;
using System.Net;
using System.Net.NetworkInformation;
using System.Net.Sockets;
using System.Text;
using System.Threading;
using System.Threading.Tasks;

internal static class TrendFlowBridge
{
    internal const int Port = 38641;
    const string Target = "chatgpt.com:443";
    const string Connect = "CONNECT " + Target + " HTTP/1.1";
    static readonly Encoding Ascii = Encoding.ASCII;

    // Read only the HTTP envelope. Never decode, log or terminate tunneled TLS.
    static string[] Header(NetworkStream stream)
    {
        byte[] data = new byte[4096];
        for (int i = 0; i < data.Length; i++)
        {
            int b = stream.ReadByte();
            if (b < 0 || (b < 32 && b != 13 && b != 10) || b > 126)
                throw new InvalidDataException();
            data[i] = (byte)b;
            if (i >= 3 && data[i-3] == 13 && data[i-2] == 10 && data[i-1] == 13 && b == 10)
                return Ascii.GetString(data, 0, i-3).Split(new[]{"\r\n"}, StringSplitOptions.None);
        }
        throw new InvalidDataException();
    }

    static void Send(NetworkStream stream, string message)
    {
        byte[] bytes = Ascii.GetBytes(message);
        stream.Write(bytes, 0, bytes.Length);
    }

    internal static void Handle(TcpClient client, IPAddress allowed, int upstreamPort)
    {
        using (client)
        using (var upstream = new TcpClient(AddressFamily.InterNetwork))
        using (var deadline = new Timer(_ => {client.Close(); upstream.Close();}, null, 8000, Timeout.Infinite))
        {
            if (!((IPEndPoint)client.Client.RemoteEndPoint).Address.Equals(allowed)) return;
            var input = client.GetStream();
            var lines = Header(input);
            if (lines[0] != Connect || lines.Skip(1).Any(line =>
                !line.Equals("Host: " + Target, StringComparison.OrdinalIgnoreCase) &&
                !line.StartsWith("User-Agent: ", StringComparison.OrdinalIgnoreCase) &&
                !line.Equals("Proxy-Connection: Keep-Alive", StringComparison.OrdinalIgnoreCase)))
            {
                Send(input, "HTTP/1.1 403 Forbidden\r\nConnection: close\r\n\r\n");
                return;
            }
            upstream.Connect(IPAddress.Loopback, upstreamPort);
            var output = upstream.GetStream();
            Send(output, Connect + "\r\nHost: " + Target + "\r\n\r\n");
            var status = Header(output)[0].Split(' ');
            if (status.Length < 2 || (status[0] != "HTTP/1.1" && status[0] != "HTTP/1.0") || status[1] != "200")
            {
                Send(input,"HTTP/1.1 502 Bad Gateway\r\n\r\n");
                return;
            }
            Send(input,"HTTP/1.1 200 Connection Established\r\n\r\n");
            deadline.Change(90000, Timeout.Infinite);
            Task.WaitAny(input.CopyToAsync(output), output.CopyToAsync(input));
        }
    }

    static int Main(string[] args)
    {
        TcpListener listener = null;
        try
        {
            if (args.Length != 3) return 2;
            IPAddress host = IPAddress.Parse(args[0]), guest = IPAddress.Parse(args[1]);
            if (host.AddressFamily != AddressFamily.InterNetwork || guest.AddressFamily != AddressFamily.InterNetwork ||
                host.Equals(IPAddress.Any) || guest.Equals(IPAddress.Any) || host.Equals(guest) || IPAddress.IsLoopback(guest)) return 2;
            var nic = NetworkInterface.GetAllNetworkInterfaces().Single(n => n.Name == "vEthernet (WSL)" &&
                n.OperationalStatus == OperationalStatus.Up && n.GetIPProperties().UnicastAddresses.Any(a => a.Address.Equals(host)));
            if (IPAddress.IsLoopback(host)) return 2;
            int upstream = int.Parse(args[2]);
            if (upstream < 1 || upstream > 65535 || upstream == Port) return 2;
            listener = new TcpListener(host,Port);
            listener.ExclusiveAddressUse = true;
            listener.Start(1);
            using (var lifetime = new Timer(_ => Environment.Exit(3), null, 180000, Timeout.Infinite))
            {
                // One approved source connection per launch. Close the listener before tunneling.
                while (true)
                {
                    var client = listener.AcceptTcpClient();
                    if (!((IPEndPoint)client.Client.RemoteEndPoint).Address.Equals(guest)) {client.Close(); continue;}
                    listener.Stop();
                    Handle(client,guest,upstream);
                    return 0;
                }
            }
        }
        catch (Exception) { return 1; }
        finally { if (listener != null) listener.Stop(); }
    }
}
