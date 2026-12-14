"""Windows frontend for the two WSL loopback sockets. No public interfaces."""
import asyncio
import ipaddress
import sys

host, network = sys.argv[1:3]
home = ipaddress.ip_network(network)
assert ipaddress.ip_address(host) in home and home.is_private


async def client(reader, writer):
    local = writer.get_extra_info("sockname")[0]
    peer = ipaddress.ip_address(writer.get_extra_info("peername")[0])
    backend = None
    try:
        if local == host and peer not in home:
            return
        upstream, backend = await asyncio.wait_for(
            asyncio.open_connection("127.0.0.1", 8651 if local == host else 8652), 5)
        async def pump(src, dst):
            while data := await src.read(65536):
                dst.write(data)
                await dst.drain()
        # The backend sends HTTP/1.0 with connection close.
        sender = asyncio.create_task(pump(reader, backend))
        try:
            await asyncio.wait_for(pump(upstream, writer), 120)
        finally:
            sender.cancel()
            await asyncio.gather(sender, return_exceptions=True)
    except (OSError, asyncio.TimeoutError):
        pass
    finally:
        if backend:
            backend.close()
        writer.close()


async def listen(ip):
    while True:
        try:
            server=await asyncio.start_server(client, ip, 8650)
            print("Listening", ip, flush=True)
            async with server:
                await server.serve_forever()
        except OSError:
            # IP Helper may already own this specific address. Never take it over.
            await asyncio.sleep(15)


async def main():
    await asyncio.gather(*(listen(ip) for ip in ("127.0.0.1", "::1", host)))


asyncio.run(main())
