from bytecode import OpCode, Bytecode
import struct

O = OpCode

class BytecodeVM:
    def __init__(self):
        self.stack = []
        self.variables = []
        # instruction pointer always at next instruction
        # and will be manipulated by certain opcodes
        self.ip = 0

    def push(self, val):
        self.stack.append(val)

    def pop(self):
        return self.stack.pop()

    def load(self, index):
        return self.variables[index]

    def store(self, index, val):
        self.variables[index] = val

    def read_var(self, p):
        var = p[self.ip]
        self.ip += 1
        return var

    def read_const(self, p):
        const = struct.unpack_from('<q', p, self.ip)[0]
        self.ip += 8
        return const

    def interp(self, p):
        # check first 4 bytes for magic number and number of variables in program
        if p[0:3] != b'TGB':
            raise ValueError(f'Invalid program for this interpreter')
        self.variables = [0] * p[3] # allocate space for all necessary variables

        self.ip = 4 # 5th byte, start of instructions
        while self.ip < len(p):
            instr = p[self.ip]
            self.ip += 1
            match instr:
                # operations with arguments, they DO call a read_...() to advance ip
                case O.LOAD_CONST:
                    self.push(self.read_const(p))
                case O.LOAD_VAR:
                    val = self.load(self.read_var(p))
                    self.push(val)
                case O.STORE_VAR:
                    var = self.read_var(p)
                    val = self.pop()
                    self.store(var, val)
                # no arguments, they DON'T call a read_...() to advance ip
                case O.ADD:
                    right = self.pop()
                    left = self.pop()
                    self.push(left + right)
                case O.SUBTRACT:
                    right = self.pop()
                    left = self.pop()
                    self.push(left - right)
                case O.NEGATE:
                    operand = self.pop()
                    self.push(-operand)
                case O.PRINT:
                    print(self.pop())
                case O.INPUT:
                    self.push(int(input()))

    def load_binary_text(self, filename: str) -> bytearray:
        with open(filename, "r") as f:
            text = f.read()
        # split by spaces, convert binary to int, shove into list
        bytes_list = [int(byte_str, 2) for byte_str in text.split() if byte_str]
        return bytearray(bytes_list)


def interp_bytecode(p):
    BytecodeVM().interp(p)

def interp_from_file(filename: str):
    b = BytecodeVM()
    p = b.load_binary_text(filename)
    b.interp(p)

if __name__ == '__main__':
    from ast import *
    import textwrap

#    # 1. Initialize large multi-byte numbers & negative numbers
#    a = 1000000
#    b = -250000
#    c = 9876543210
#    d = -9876543200
#
#    # 2. Test binary addition and subtraction across multi-byte boundaries
#    e = a + b  # e = 1000000 + (-250000) = 750000
#    f = c + d  # f = 9876543210 + (-9876543200) = 10
#
#    # 3. Test non-commutative subtraction order (stack pop order check)
#    g = e - f  # g = 750000 - 10 = 749990
#    h = f - e  # h = 10 - 750000 = -749990
#
#    # 4. Test unary negation on variables and constants
#    i = -g  # i = -749990
#    j = -h  # j = -(-749990) = 749990
#
#    # 5. Combined checks and outputs
#    res1 = g + i  # res1 = 749990 + (-749990) = 0
#    res2 = h + j  # res2 = -749990 + 749990 = 0
#    res3 = g - h  # res3 = 749990 - (-749990) = 1499980

#    print(res1)
#    print(res2)
#    print(res3)

    source_code = textwrap.dedent("""
    a = 1000000
    b = -250000
    c = 9876543210
    d = -9876543200

    e = a + b
    f = c + d

    g = e - f
    h = f - e

    i = -g
    j = -h

    res1 = g + i
    res2 = h + j
    res3 = g - h

    print(res1)
    print(res2)
    print(res3)
    """)

    print("================ 1. PARSING SOURCE ================")
    parsed_ast = parse(source_code)
    print("Parsed AST successfully.")

    print("\n=========== 2. SELECTING INSTRUCTIONS =============")
    compiler = Bytecode()
    instructions = compiler.select_instructions(parsed_ast)
    print(f"Instruction stream ({len(instructions)} tokens):")
    print(instructions)

    print("\n============== 3. EMITTING BYTECODE ===============")
    raw_bytecode = compiler.emit_bytecode(instructions)
    print(f"Generated {len(raw_bytecode)} raw bytes:")
    print(raw_bytecode)

    print("\n=========== 4. WRITING TO BINARY FILE =============")
    filename = "bin_prog"
    # Convert every byte to 8-bit binary string '01010100 ...'
    compiler.save_spaced_binary(raw_bytecode, filename)
    print(f"Saved binary stream to '{filename}'.")

    print("\n========= 5. RUNNING VM FROM BINARY FILE ==========")
    vm = BytecodeVM()
    loaded_bytes = vm.load_binary_text(filename)

    print("--- Program Output ---")
    vm.interp(loaded_bytes)
    print("----------------------")