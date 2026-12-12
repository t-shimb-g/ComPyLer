import itertools
from ast import *
from utils import *
from x86 import *
import var
from enum import IntEnum
import struct

class OpCode(IntEnum):
    # stack manipulation
    LOAD_CONST = 0x01
    LOAD_VAR   = 0x02
    STORE_VAR  = 0x03
    # arithmetic
    ADD        = 0x04
    SUBTRACT   = 0x05
    NEGATE     = 0x06
    # functions
    PRINT      = 0x07
    INPUT      = 0x08

O = OpCode

class Bytecode(var.Var):
    ######################################################################
    # Select Instructions override
    ######################################################################
    def select_arg(self, e: expr):
        match e:
            case Name(id):
                return [O.LOAD_VAR, id]

            case Constant(value):
                return [O.LOAD_CONST, value]

            # Throw error for _
            case _:
                raise ValueError('select_arg unhandled: ' + str_ast(e))

            
    def select_op(self, op: operator) -> OpCode:
        """Translate operators in Lvar to opcodes"""
        match op:
            case Add():
                return O.ADD
            case Sub():
                return O.SUBTRACT
            case USub():
                return O.NEGATE
            case _:
                raise ValueError('select_op unhandled: ' + str_ast(op))

            
    def select_stmt(self, s: stmt):
        match s:
            # print(operand)
            case Expr(Call(Name('print'), [operand])):
                src = self.select_arg(operand)
                return [*src,
                        O.PRINT]

            # input_int()
            case Expr(Call(Name('input_int'), [])):
                return [O.INPUT]

            case Expr(_):
                return []

            # x = input_int()
            case Assign([Name(dest)], Call(Name('input_int'), [])):
                return [O.INPUT,
                        O.STORE_VAR, dest]

            # x = -operand
            case Assign([Name(dest)], UnaryOp(op, operand)):
                operator = self.select_op(op)
                src = self.select_arg(operand)
                return [*src,
                        operator,
                        O.STORE_VAR, dest]

            # general x = left op right
            case Assign([Name(dest)], BinOp(left, op, right)):
                l_arg = self.select_arg(left)
                r_arg = self.select_arg(right)
                operator = self.select_op(op)
                return [*l_arg,
                        *r_arg,
                        operator,
                        O.STORE_VAR, dest]

            # x = y or x = 42
            case Assign([Name(dest)], rhs) if isinstance(rhs, (Constant, Name)):
                src = self.select_arg(rhs)
                return [*src,
                        O.STORE_VAR, dest]
                        
            case _:
                raise ValueError('select_stmt unhandled: ' + str(s))
            

    def select_instructions(self, p: Module):
        match p:
            case Module(body):
                new_stmts = [self.select_stmt(s) for s in body]
                # flatten the list of lists of statements
                flattened = list(itertools.chain.from_iterable(new_stmts))
                return flattened # list of OpCodes and arguments

    ######################################################################
    # Emit bytecode
    ######################################################################
    def emit_bytecode(self, p: list) -> bytearray:
        instructions = bytearray()
        variables = []

        ip = 0
        while ip < len(p):
            byte = p[ip]
            ip += 1

            instructions.append(int(byte))
            if byte == O.LOAD_CONST:
                val = p[ip] # ip already at next instruction index
                ip += 1 # move past constant
                instructions.extend(struct.pack('<q', val)) # pack as 8-byte signed integer

            elif byte == O.LOAD_VAR or byte == O.STORE_VAR:
                var_name = p[ip]
                ip += 1
                if var_name not in variables:
                    variables.append(var_name)
                instructions.append(variables.index(var_name))

        output = bytearray(b'TGB')
        output.append(len(variables))
        output.extend(instructions)
        return output

    def save_spaced_binary(self, data: bytearray, filename: str):
        bits = " ".join(f"{b:08b}" for b in data)
        with open(filename, "w") as f:
            f.write(bits)


