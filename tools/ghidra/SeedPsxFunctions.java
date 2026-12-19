// Pre-analysis: disassemble from the entry point and from every MIPS stack-frame prologue
// (addiu sp,sp,-N) so raw PS-X EXE code is found without a loader.
import ghidra.app.script.GhidraScript;
import ghidra.program.model.address.*;
import ghidra.program.model.mem.*;
import ghidra.app.cmd.disassemble.DisassembleCommand;
import ghidra.app.cmd.function.CreateFunctionCmd;

public class SeedPsxFunctions extends GhidraScript {
    @Override
    public void run() throws Exception {
        Address entry = toAddr(Long.parseLong(getScriptArgs()[0].replace("0x",""), 16));
        Memory mem = currentProgram.getMemory();
        AddressSet seeds = new AddressSet();
        seeds.add(entry);
        int count = 0;
        for (MemoryBlock b : mem.getBlocks()) {
            Address a = b.getStart();
            while (a.compareTo(b.getEnd()) < 0) {
                int w = mem.getInt(a);
                // addiu sp,sp,imm with negative imm: 0x27bdXXXX, high bit of imm set
                if ((w & 0xffff8000) == 0x27bd8000) {
                    seeds.add(a); count++;
                }
                a = a.add(4);
            }
        }
        println("prologue seeds: " + count);
        new DisassembleCommand(seeds, null, true).applyTo(currentProgram, monitor);
        for (AddressRange r : seeds) {
            Address s = r.getMinAddress();
            if (getFunctionAt(s) == null) new CreateFunctionCmd(s).applyTo(currentProgram, monitor);
        }
        if (getFunctionAt(entry) == null) createFunction(entry, "entry");
    }
}
