from ast import *
from type_check_Lif import TypeCheckLif
from utils import *


# @dataclass(eq=True)
# class TupleType(Type):
#     types: list[Type]

#     def __str__(self):
#         return 'tuple[' + ','.join([str(p) for p in self.types]) + ']'

class TypeCheckLtup(TypeCheckLif):
    def check_type_equal(self, type1, type2, e):
        match type1:
            case TupleType(left):
                match type2:
                    case TupleType(right):
                        for t1, t2 in zip(left, right):
                            self.check_type_equal(t1, t2, e)
                    case _:
                        raise TypeError(f"Types: {type1} and {type2} are incompatible")
            case _:
                super().check_type_equal(type1, type2, e)

    
    def type_check_exp(self, e, env):
        match e:
            case Compare(left, [cmp], [right]) if isinstance(cmp, Is):
                l = self.type_check_exp(left, env)
                r = self.type_check_exp(right, env)
                self.check_type_equal(l, r, e)
                return BoolType()
            
            case Tuple(es, Load()):
                ts = [self.type_check_exp(e, env) for e in es]
                e.has_type = TupleType(ts) # needed for Allocate!
                return e.has_type
            
            case Subscript(tup, Constant(index), Load()):
                tuple_type = self.type_check_exp(tup, env)
                index_type = self.type_check_exp(Constant(index), env)
                self.check_type_equal(index_type, IntType(), e)
                match tuple_type:
                    case TupleType(elements):
                        return elements[index]
                    case _:
                        raise TypeError(f"subscript expected a tuple, not {e}")

            case Call(Name('len'), [tup]):
                tuple_type = self.type_check_exp(tup, env)
                match tuple_type:
                    case TupleType(_):
                        return IntType() # length is int!
                    case _:
                        raise TypeError(f"argument to len() must be a tuple")

            # after expose_allocation
            case GlobalValue(name):
                return IntType()

            case Allocate(length, typ):
                match typ:
                    case TupleType(_):
                        e.has_type = typ
                        return typ
                    case _:
                        raise TypeError(f'Allocate expectec tuple, not {typ}')
                return typ

            case _:
                return super().type_check_exp(e, env)


    def type_check_stmts(self, ss, env):
        if len(ss) == 0:
            return

        match ss[0]:
            case Collect(size):
                return self.type_check_stmts(ss[1:], env)

            case Assign([Subscript(tup, Constant(index), Store())], value):
                tuple_type = self.type_check_exp(tup, env)
                tup.has_type = tuple_type
                value_type = self.type_check_exp(value, env)
                match tuple_type:
                    case TupleType(ts):
                        self.check_type_equal(ts[index], value_type, ss[0])
                    case _:
                        raise TypeError(f'expected tuple, not {ss[0]}')
                return self.type_check_stmts(ss[1:], env)

            case _:
                return super().type_check_stmts(ss, env)


if __name__ == '__main__':
    ast = parse('t = (1, 2); t0 = t[0]; print(t0)')
    TypeCheckLtup().type_check(ast)
