from ast import *
from utils import *
from x86 import *
from cond import Conditionals

class Tuples(Conditionals):
    def shrink_exp(self, e: expr) -> expr:
        match e:
            case Tuple(es, Load()):
                new_es = [self.shrink_exp(e) for e in es]
                return Tuple(new_es, Load())

            case Subscript(tup, index, Load()):
                return Subscript(self.shrink_exp(tup),
                                 self.shrink_exp(index), Load())

            case _:
                return super().shrink_exp(e)

    def expose_allocation(self, p: Module) -> Module:
        match p:
            case Module(body):
                return Module([self.expose_alloc_stmt(s) for s in body])

    def expose_alloc_stmt(self, s: stmt) -> stmt:
        match s:
            case Assign(targets, value):
                return Assign(targets, self.expose_alloc_exp(value))

            case Expr(value): # print((1, 2, 3))
                return Expr(self.expose_alloc_exp(value))

            case If(test, body, orelse):
                new_test = self.expose_alloc_exp(test)
                new_body = [self.expose_alloc_stmt(s) for s in body]
                new_orelse = [self.expose_alloc_stmt(s) for s in orelse]
                return If(new_test, new_body, new_orelse)

            case _:
                raise Exception(f'expose_alloc_stmt: unexpected {s}')

    def expose_alloc_exp(self, e: expr) -> expr:
        match e:
            case Name(id):
                return e

            case Constant(value):
                return e

            case BinOp(left, op, right):
                l = self.expose_alloc_exp(left)
                r = self.expose_alloc_exp(right)
                return BinOp(l, op, r)

            case UnaryOp(op, operand):
                rand = self.expose_alloc_exp(operand)
                return UnaryOp(op, rand)

            case Call(func, args):
                fun = self.expose_alloc_exp(func)
                new_args = [self.expose_alloc_exp(arg) for arg in args]
                return Call(fun, new_args)

            case IfExp(test, body, orelse):
                tst = self.expose_alloc_exp(test)
                bod = self.expose_alloc_exp(body)
                els = self.expose_alloc_exp(orelse)
                return IfExp(tst, bod, els)

            case Begin(body, result):
                new_body = [self.expose_alloc_stmt(s) for s in body]
                new_result = self.expose_alloc_exp(result)
                return Begin(new_body, new_result)

            case Compare(left, [op], [right]):
                l = self.expose_alloc_exp(left)
                r = self.expose_alloc_exp(right)
                return Compare(l, [op], [r])

            # only case that does something!
            case Tuple(es, Load()):
                new_es = [self.expose_alloc_exp(e) for e in es]
                alloc = Allocate(len(new_es), e.has_type) # the e we matched on
                return self.expose_alloc_tuple(new_es, e.has_type, alloc)

            case Subscript(tup, index, Load()):
                return Subscript(self.expose_alloc_exp(tup), self.expose_alloc_exp(index), Load())

            case _:
                raise Exception(f'expose_alloc_exp: unexpected {e}')


    def expose_alloc_tuple(self, es, tupleType, allocExp):
        n = len(es)
        size = 8 * (n + 1) # size in bytes for a single tuple

        # for each tuple element, generate a temporary and assign each one
        assign_es = [] # assign stmts for temps
        es_temps = [] # for Subscript assigns below
        for e in es:
            tmp = Name(generate_name('init'))
            assign_es.append(Assign([tmp], e))
            es_temps.append(tmp)

        # compute size for tuple
        freeptr_size = BinOp(GlobalValue('free_ptr'), Add(), Constant(size))
        comp = Compare(freeptr_size, [Lt()], [GlobalValue('fromspace_end')])
        if_block = If(comp, [], [Collect(size)])

        vec = Name(generate_name('alloc'))

        # either option below renders one of the parameters redundant
        assign_vec = Assign([vec], allocExp)
        # assign_vec = Assign([vec], Allocate(n, tupleType)) <--- alternate version

        # assign Subscript(vec, index) = vec.index
        assign_subs = [Assign( [Subscript(vec, Constant(i), Store())], val) for i, val in enumerate(es_temps)]

        return Begin(assign_es + [if_block] + [assign_vec] + assign_subs, vec)


    ###########################################################################
    # Remove Complex Operands
    ###########################################################################

    def rco_exp(self, e: expr, need_atomic: bool) -> tuple[expr, Temporaries]:
        match e:
            # Begin handled here because previous pass now adds Begin
            case Begin(body, result):
                sss = [self.rco_stmt(s) for s in body]
                (new_result, bs) = self.rco_exp(result, False)
                ss = make_assigns(bs)
                new_e = Begin(sum(sss, []) + ss, new_result)
                if need_atomic:
                    tmp = Name(generate_name('tmp'))
                    return (tmp, [(tmp, new_e)])
                else:
                    return (new_e, [])

            case GlobalValue(name):
                return (e, [])

            case Allocate(length, ty):
                if need_atomic:
                    tmp = Name(generate_name('tmp'))
                    return (tmp, [(tmp, e)])
                else:
                    return (e, [])

            case Subscript(tup, index, Load()):
                (new_tup, bs1) = self.rco_exp(tup, True)
                (new_index, bs2) = self.rco_exp(index, True)
                new_e = Subscript(new_tup, new_index, Load())
                if need_atomic:
                    tmp = Name(generate_name('tmp'))
                    return (tmp, bs1 + bs2 + [(tmp, new_e)])
                else:
                    return (new_e, bs1 + bs2)

            case _:
                return super().rco_exp(e, need_atomic)

    def rco_stmt(self, s: stmt) -> list[stmt]:
        match s:
            case Assign([Subscript(tup, index, Store())], value):
                new_tup, bs1 = self.rco_exp(tup, True)
                new_value, bs2 = self.rco_exp(value, True)
                return [Assign([lhs], rhs) for (lhs, rhs) in bs1] \
                    + [Assign([lhs], rhs) for (lhs, rhs) in bs2] \
                    + [Assign([Subscript(new_tup, index, Store())], new_value)]

            case Collect(amount):
                return [Collect(amount)]

            case _:
                return super().rco_stmt(s)


    ############################################################################
    # Explicate Control
    ############################################################################

    def explicate_pred(self, cnd: expr, thn: list[stmt], els: list[stmt],
                       basic_blocks: dict[str, list[stmt]]) -> list[stmt]:
        match cnd:
            case Subscript(tup, index, Load()):
                tmp = generate_name('tmp')
                assn = [Assign([Name(tmp)], cnd)]
                return assn + self.generic_explicate_pred(Name(tmp), thn, els, basic_blocks)

            case _:
                return super().explicate_pred(cnd, thn, els, basic_blocks)

    def explicate_stmt(self, s: stmt, cont: list[stmt],
                       basic_blocks: dict[str, list[stmt]]) -> list[stmt]:
        match s:
            case Collect(amount):
                return [Collect(amount)] + cont

            case _:
                return super().explicate_stmt(s, cont, basic_blocks)




    ###########################################################################
    # Select Instructions
    ###########################################################################

    def select_op(self, op: operator) -> str:
        match op:
            case Is():
                return 'e' # for jmp equals (je)
            case _:
                return super().select_op(op)

    def is_root_type(self, t): # if tuple?
        match t:
            case TupleType(ts):
                return True
            case _:
                return False

    def select_arg(self, a: expr) -> arg:
        match a:
            case GlobalValue(name):
                return Global(name) # access free_ptr

            case _:
                return super().select_arg(a)

    def select_stmt(self, s: stmt) -> list[instr]:
        match s:
            case Assign([lhs], Allocate(length, TupleType(ts))):
                new_lhs = self.select_arg(lhs)
                size = (length + 1) * 8 # +1 for header
                is_not_fwd_tag = 1 # 0 means it IS a forwarding pointer
                ptr_tag = 0
                i = 7
                for t in ts:
                    ptr_tag |= bool2int(self.is_root_type(t)) << i # or-equals, shift left by i bits
                    i += 1

                length_tag = length << 1

                tag = ptr_tag | length_tag | is_not_fwd_tag

                return [Instr('movq', [Global('free_ptr'), Reg('r11')]), # where we will allocate
                        Instr('addq', [Immediate(size), Global('free_ptr')]), # *free_ptr += size
                        Instr('movq', [Immediate(tag), Deref('r11', 0)]), # *r11 = tag
                        Instr('movq', [Reg('r11'), new_lhs])]

            case Collect(size):
                return [Instr('movq', [Reg('r15'), Reg('rdi')]),
                        Instr('movq', [Immediate(size), Reg('rsi')]),
                        Callq('collect', 2)]

            case Assign([lhs], Subscript(tup, index, Load())):
                # Reading from the tuple subscript  e.g. lhs = rhs[0]
                new_lhs = self.select_arg(lhs)
                new_tup = self.select_arg(tup)
                new_index = self.select_arg(index).value # Immediate(1) => .value + 2
                return [Instr('movq', [new_tup, Reg('r11')]),
                        Instr('movq', [Deref('r11', 8 * (new_index + 1)), new_lhs])]

            case Assign(Subscript(tup, index, Store()), rhs):
                # Storing to the tuple subscript  e.g. lhs[0] = rhs
                new_rhs = self.select_arg(rhs)
                new_tup = self.select_arg(tup)
                new_index = self.select_arg(index).value # Immediate(1) => .value + 2
                return [Instr('movq', [new_tup, Reg('r11')]),
                        Instr('movq', [new_rhs, Deref('r11', 8 * (new_index + 1))])]

            # lhs = len(tup)
            case Assign([lhs], Call(Name('len'), [tup])):
                new_lhs = self.select_arg(lhs)
                new_tup = self.select_arg(tup)
                return [Instr('movq', [new_tup, Reg('rax')]),
                        Instr('movq', [Deref('rax', 0), Reg('rax')]), # rax = *rax
                        Instr('andq', [Immediate(126), Reg('rax')]), # 111 1111 & rax
                        Instr('sarq', [Immediate(1), Reg('rax')]), # rax = rax >> 1 , lose fwd bit
                        Instr('movq', [Reg('rax'), new_lhs])]

            case _:
                return super().select_stmt(s)


if __name__ == '__main__':
    t = Tuples()

    ast = parse()