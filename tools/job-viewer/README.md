# Foreman job viewer

Open [Work orders](http://localhost:8650/) on the game PC or [the home viewer](http://192.0.2.13:8650/) over home Wi-Fi. Use the hash to link to [a particular job](http://192.0.2.13:8650/#queue/w1-hall) or the [design library](http://192.0.2.13:8650/#designs). The documentation uses the reserved example subnet 192.0.2.0/24. Replace the address, subnet, Linux user, Windows Python path, WSL distribution and checkout location in your installed service files. The Windows address may come from DHCP. A router reservation keeps these links stable.

Open jobs follow worker priority (1 first), with earlier entries first for ties. Done shows the newest completions first. All lists open jobs, completed jobs, then cancellations. Searching keeps the same order.

The service reads the worker's existing SQLite database in read-only mode, polls the local game for elevator progress, and reads the designer's job files in place. It forwards individual design requests to the local Designer's GET route. It exposes no command or upload route. Anyone on the allowed subnet can read the job history and project files without signing in. Never forward the port from the internet.

The Windows listener uses the installed Windows Python and sends loopback traffic to the WSL backend on 8652. The LAN listener uses a separate backend socket on 8651, which checks the configured host and current gateway MAC. Windows IP Helper has a persistent port forwarding entry for the same LAN endpoint. If it already owns that address, the Python listener leaves it alone. The Windows firewall rule ForemanHomeViewer is scoped to Wi-Fi, TCP port 8650, the home IPv4 address and the home /24. The game, Grafana, the 3D viewer and the Designer API keep their existing listeners.

## Operations

Both services are enabled in satisfactory-factory.target. Check `systemctl status satisfactory-job-viewer satisfactory-job-front`. The repository unit templates are foreman-viewer.service and windows-front.service. Home settings are local to `~/.config/satisfactory-pilot/viewer-home.json` with address, network, gateway and router. For a change of address update those settings, the Windows frontend unit, the forwarding entry and the firewall rule together.

Run `python3 -B -m unittest test_viewer` in this directory for offline tests. The standalone loopback development server is `python3 -IB server.py --port 18650` with no home configuration. Production also shares the image preview scripts and CSS with the plan viewer and the Designer.

For removal disable and stop satisfactory-job-front and satisfactory-job-viewer. In elevated Windows PowerShell remove only this installation's forwarding entry and firewall rule.

```powershell
netsh.exe interface portproxy delete v4tov4 listenaddress=192.0.2.13 listenport=8650
Remove-NetFirewallRule -Name ForemanHomeViewer
```
