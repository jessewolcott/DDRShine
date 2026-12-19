-- Write every input port field (name, type, default, mask) to $DDRS_PORTS_OUT (default ports.txt), then exit.
local f = io.open(os.getenv("DDRS_PORTS_OUT") or "ports.txt", "w")
for tag, port in pairs(manager.machine.ioport.ports) do
  for name, field in pairs(port.fields) do
    f:write(tag, " | ", name, " | type=", tostring(field.type), " | default=", tostring(field.defvalue), " | mask=", tostring(field.mask), "\n")
  end
end
f:close()
manager.machine:exit()
