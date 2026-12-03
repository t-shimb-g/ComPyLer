from ast import *
import Lif
from utils import *

class InterpLtup(Lif.InterpLif):
    def interp_cmp(self, cmp):
        match cmp:
            case Is():
                return lambda x, y: x is y
            case _:
                return super().interp_cmp(cmp)

    def interp_exp(self, e, env):
        match e:
            case Tuple(es, Load()):
                return [self.interp_exp(e, env) for e in es] # for mutability
            case Subscript(tup, index, Load()):
                t = self.interp_exp(tup, env)
                n = self.interp_exp(index, env)
                return t[n]
            case Call(Name('len', [tup])):
                t = self.interp_exp(tup, env)
                return len(t)

            # after expose_allocation
            case Allocate(length, _):
                return [None] * length # uninitialized array 
            case GlobalValue(_):
                return 0 # choose free_ptr = 0x0
            
            case _:
                return super().interp_exp(e, env)

    def interp_stmt(self, s, env, cont):
        match s:
            case Collect(size):
                return self.interp_stmts(cont, env)
            case Assign([Subscript(tup, index)], value):
                tup = self.interp_exp(tup, env)
                index = self.interp_exp(index, env)
                tup[index] = self.interp_exp(value, env) # update element
                return self.interp_stmt(s, env, cont)

            case _:
                return super().interp_stmt(s, env, cont)


def interp_Ltup(ast):
    InterpLtup().interp(ast)


if __name__ == '__main__':
    ast = parse('t = (1, 2); t0 = t[0]; print(t0)')
    interp_Ltup(ast)
