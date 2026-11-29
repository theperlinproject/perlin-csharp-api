#!/usr/bin/env python3
"""Strict, small C# source-to-C frontend for standalone Perlin guests.

This deliberately accepts a documented C# subset, not arbitrary .NET code.
Unknown syntax/types are errors rather than being copied into generated C.
"""
from dataclasses import dataclass
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BINDINGS = json.loads((ROOT / 'bindings.json').read_text(encoding='utf-8'))
CT = {'void':'void','bool':'bool','int':'int32_t','uint':'uint32_t',
      'long':'int64_t','ulong':'uint64_t','float':'float','double':'double','string':'perlin_str'}
NUM = set(CT) - {'void','bool','string'}
STATUS = {'Ok':'PERLIN_STATUS_OK','UnknownOp':'PERLIN_STATUS_UNKNOWN_OP',
          'Denied':'PERLIN_STATUS_DENIED','BadArguments':'PERLIN_STATUS_BAD_ARGUMENTS',
          'Unavailable':'PERLIN_STATUS_UNAVAILABLE','NotFound':'PERLIN_STATUS_NOT_FOUND',
          'Failed':'PERLIN_STATUS_FAILED'}
# Handler names, parameters (in C# order), C SDK event symbol and decoder.
EVENTS = {
    'OnEnable': ([], 'LOAD', None, []),
    'OnDisable': ([], 'UNLOAD', None, []),
    'OnTick': (['float','ulong'], 'TICK', 'Tick', ['dt','tick']),
    'OnFrame': (['float','float','int','int'], 'FRAME', 'Frame', ['dt','fps','guiWidth','guiHeight']),
    'OnChatReceived': (['string','string'], 'CHAT_RECEIVED', 'Chat', ['sender','message']),
    'OnKey': (['string','bool'], 'KEY', 'Key', ['id','down']),
    'OnCommand': (['string','string','ulong'], 'COMMAND', 'Command', ['name','args','player']),
}
TOKEN = re.compile(r'\s+|//[^\n]*|/\*[\s\S]*?\*/|"(?:[^"\\\r\n]|\\["\\nrt0])*"|(?:[0-9]+\.[0-9]+(?:[eE][+-]?[0-9]+)?[fFdD]?|[0-9]+[eE][+-]?[0-9]+[fFdD]?|[0-9]+[fFdD]|[0-9]+(?:[uU][lL]?|[lL][uU]?)?)(?![\w.])|[A-Za-z_][A-Za-z_0-9]*|==|!=|<=|>=|&&|\|\||[{}();,.=+*/%<>!-]')
KEYWORDS = set('using namespace public private static class void bool int uint long ulong float double string if else while return break continue true false out var new this base null for switch case default try catch finally throw unchecked checked ref in params struct enum interface event delegate readonly const internal protected async await yield do lock goto operator implicit explicit abstract virtual override sealed unsafe fixed stackalloc sizeof typeof is as'.split())

class CompileError(Exception): pass

@dataclass
class Token:
    text: str
    line: int

@dataclass
class Method:
    name: str
    result: str
    params: list
    body: list
    public: bool

class Parser:
    def __init__(self, source):
        self.tokens = []
        at = 0
        line = 1
        while at < len(source):
            m = TOKEN.match(source, at)
            if not m:
                raise CompileError(f'line {line}: unsupported token near {source[at:at+24]!r}')
            val = m.group(0)
            if not (val.isspace() or val.startswith('//') or val.startswith('/*')):
                self.tokens.append(Token(val, line))
            line += val.count('\n'); at = m.end()
        self.tokens.append(Token('<EOF>',line)); self.i = 0
    def peek(self, offset=0): return self.tokens[min(self.i+offset, len(self.tokens)-1)].text
    def fail(self, message): raise CompileError(f'line {self.tokens[self.i].line}: {message}')
    def pop(self):
        x = self.peek()
        if x == '<EOF>': self.fail('unexpected end of file')
        self.i += 1
        return x
    def take(self, s):
        if self.peek() == s: self.i += 1; return True
        return False
    def expect(self, s):
        if not self.take(s): self.fail(f'expected {s!r}, got {self.peek()!r}')
    def ident(self):
        x = self.peek()
        if not re.fullmatch(r'[A-Za-z_][A-Za-z_0-9]*', x) or x in KEYWORDS or x in {'Api','Status','Plugin','Perlin'}:
            self.fail(f'expected identifier, got {x!r}')
        return self.pop()
    def typ(self, allow_void=False):
        t = self.peek()
        if t not in CT or (t == 'void' and not allow_void): self.fail(f'unsupported type {t!r}')
        return self.pop()
    def parse(self):
        self.expect('using'); self.expect('Perlin'); self.expect(';')
        if self.take('namespace'):
            self.ident()
            while self.take('.'): self.ident()
            self.expect(';')
        self.expect('public'); self.expect('static'); self.expect('class'); self.expect('Plugin'); self.expect('{')
        fields = {}; methods = {}
        while not self.take('}'):
            visibility = self.pop()
            if visibility not in ('public','private'): self.fail('members must be public or private static')
            self.expect('static'); t = self.typ(True); name = self.ident()
            if name in fields or name in methods: self.fail(f'duplicate member {name}; overloading is not supported')
            if self.take('('):
                params = []
                if not self.take(')'):
                    while True:
                        pt = self.typ(); pn = self.ident()
                        if any(n == pn for _, n in params): self.fail(f'duplicate parameter {pn}')
                        params.append((pt,pn))
                        if self.take(')'): break
                        self.expect(',')
                methods[name] = Method(name,t,params,self.block(),visibility=='public')
            else:
                if t not in NUM | {'bool'}: self.fail('static fields must be numeric or bool')
                self.expect('='); value = self.expr(); self.expect(';')
                fields[name] = (t,value)
        if self.peek() != '<EOF>': self.fail('only one Plugin class is supported')
        if 'OnEnable' not in methods: self.fail('Plugin must declare public static void OnEnable()')
        for name,m in methods.items():
            if name in EVENTS:
                if not m.public or m.result!='void' or [t for t,_ in m.params]!=EVENTS[name][0]:
                    self.fail(f'invalid handler signature for {name}: public static void {name}({", ".join(EVENTS[name][0])})')
        return fields, methods
    def block(self):
        self.expect('{'); result = []
        while not self.take('}'):
            result.append(self.stmt())
        return result
    def stmt(self):
        line = self.tokens[self.i].line
        if self.take('if'):
            self.expect('('); cond=self.expr(); self.expect(')'); yes=self.block()
            no=self.block() if self.take('else') else []
            return ('if',line,cond,yes,no)
        if self.take('while'):
            self.expect('('); cond=self.expr(); self.expect(')'); return ('while',line,cond,self.block())
        if self.take('return'):
            v = None if self.peek()==';' else self.expr(); self.expect(';'); return ('return',line,v)
        if self.peek() in ('break','continue'):
            k=self.pop(); self.expect(';'); return (k,line)
        if self.peek() in CT and self.peek()!='void':
            t=self.typ(); n=self.ident(); self.expect('='); v=self.expr(); self.expect(';'); return ('local',line,t,n,v)
        if self.peek(1)=='=':
            name=self.ident(); self.expect('='); v=self.expr(); self.expect(';'); return ('assign',line,name,v)
        e=self.expr(); self.expect(';'); return ('expr',line,e)
    PRECEDENCE = {'||':1,'&&':2,'==':3,'!=':3,'<':4,'<=':4,'>':4,'>=':4,'+':5,'-':5,'*':6,'/':6,'%':6}
    def expr(self, min_prec=1):
        line=self.tokens[self.i].line
        if self.peek() in ('!','-','+'):
            op=self.pop(); e=('unary',line,op,self.expr(7))
        elif self.take('('):
            e=self.expr(); self.expect(')')
        elif self.peek() in ('true','false') or self.peek().startswith('"') or self.peek()[0].isdigit():
            e=('literal',line,self.pop())
        else:
            if self.peek() in ('Api','Status'):
                name=self.pop(); self.expect('.'); name += '.'+self.ident()
            else:
                name=self.ident()
                if self.take('.'): self.fail('only Api and Status member access is supported')
            if self.take('('):
                args=[]
                if not self.take(')'):
                    while True:
                        if self.take('out'): args.append(('out',line,self.ident()))
                        else: args.append(self.expr())
                        if self.take(')'): break
                        self.expect(',')
                e=('call',line,name,args)
            else: e=('var',line,name)
        while self.PRECEDENCE.get(self.peek(),0)>=min_prec:
            op=self.pop(); rhs=self.expr(self.PRECEDENCE[op]+1); e=('binary',line,op,e,rhs)
        return e

def literal(text, line):
    if text in ('true','false'): return 'bool',text
    if text.startswith('"'):
        # Decode only the explicitly supported C# escape subset. Encode bytes
        # as three-digit C octal escapes; embedded NUL is length-preserving.
        s = re.sub(r'\\(["\\nrt0])', lambda m: {'"':'"','\\':'\\','n':'\n','r':'\r','t':'\t','0':'\0'}[m[1]], text[1:-1])
        try: b=s.encode('utf-8')
        except UnicodeEncodeError as e: raise CompileError(f'line {line}: invalid Unicode') from e
        return 'string', '(perlin_str){"'+''.join('\\%03o'%x for x in b)+'", '+str(len(b))+'u}'
    if re.fullmatch(r'[0-9]+(?:[uU][lL]?|[lL][uU]?)?',text):
        m=re.fullmatch(r'([0-9]+)([uUlL]*)',text); val=int(m[1]); suffix=m[2].lower()
        t={'':'int','u':'uint','l':'long','ul':'ulong','lu':'ulong'}[suffix]
        maxval={'int':2**31-1,'uint':2**32-1,'long':2**63-1,'ulong':2**64-1}[t]
        if val>maxval: raise CompileError(f'line {line}: integer literal out of range for {t}; use an explicit suffix')
        return t, f'(({CT[t]}){val}{"ULL" if t=="ulong" else "LL" if t=="long" else "U" if t=="uint" else ""})'
    # Floating literals: C# f/F = float, d/D or no suffix = double.
    suffix=text[-1].lower(); t='float' if suffix=='f' else 'double'
    core=text[:-1] if suffix in ('f','d') else text
    if not ('.' in core or 'e' in core.lower()): core += '.0'
    import math
    try: v=float(core)
    except ValueError as e: raise CompileError(f'line {line}: invalid floating literal') from e
    if not math.isfinite(v) or (t=='float' and abs(v)>3.4028234663852886e38):
        raise CompileError(f'line {line}: floating literal out of range')
    return t, core+('f' if t=='float' else '')

class Emitter:
    def __init__(self, fields, methods):
        self.fields=fields; self.methods=methods; self.counter=0; self.lines=[]; self.indent=0
        self.scope={n:(t,'pc_field_'+n) for n,(t,_) in fields.items()}
        self.locals=set(); self.loop=0; self.result='void'
    def error(self,line,msg): raise CompileError(f'line {line}: {msg}')
    def emit(self,s=''): self.lines.append('    '*self.indent+s)
    def temp(self,t,expr=None):
        self.counter+=1; n=f'pc_tmp_{self.counter}'
        self.emit(f'{CT[t]} {n}'+(f' = {expr}' if expr is not None else '')+';')
        return n
    def lookup(self,n,l):
        if n not in self.scope: self.error(l,f'unknown variable {n}')
        return self.scope[n]
    def check(self, actual, expected, line):
        if actual != expected: self.error(line,f'expected {expected}, got {actual}; implicit numeric conversions are not supported')
    def expression(self,e):
        k,l,*a=e
        if k=='literal': return literal(a[0],l)
        if k=='var':
            n=a[0]
            if n.startswith('Status.') and n[7:] in STATUS: return 'int',STATUS[n[7:]]
            return self.lookup(n,l)
        if k=='unary':
            op,child=a; t,v=self.expression(child)
            if op=='!': self.check(t,'bool',l)
            elif t not in {'int','long','float','double'}: self.error(l,f'operator {op} unsupported for {t}')
            return t,f'({op}{v})'
        if k=='binary':
            op,left,right=a; lt,lv=self.expression(left)
            if lt=='void': self.error(l,'void expression')
            lv=self.temp(lt,lv)
            if op in ('&&','||'):
                self.check(lt,'bool',l); result=self.temp('bool',lv)
                self.emit(f'if ({"" if op=="&&" else "!"}{result}) {{'); self.indent+=1
                rt,rv=self.expression(right); self.check(rt,'bool',l); self.emit(f'{result} = {rv};')
                self.indent-=1; self.emit('}'); return 'bool',result
            rt,rv=self.expression(right); self.check(rt,lt,l); rv=self.temp(rt,rv)
            if op in ('==','!='):
                if lt=='string': return 'bool',f'({"!" if op=="!=" else ""}pc_text_equals({lv}, {rv}))'
                return 'bool',f'({lv} {op} {rv})'
            if lt not in NUM: self.error(l,f'operator {op} is not supported for {lt}')
            if op=='%' and lt in ('float','double'): self.error(l,'floating-point remainder is not supported')
            if op in ('/','%') and lt not in ('float','double'):
                # C# integer division exceptions become WebAssembly traps.
                self.emit(f'if ({rv} == 0) __builtin_trap();')
                if lt in ('int','long'):
                    mn='INT32_MIN' if lt=='int' else 'INT64_MIN'
                    if op=='/': self.emit(f'if ({lv} == {mn} && {rv} == -1) __builtin_trap();')
                    else: return lt,f'(({lv} == {mn} && {rv} == -1) ? 0 : ({lv} % {rv}))'
            return ('bool' if op in ('<','<=','>','>=') else lt),f'({lv} {op} {rv})'
        if k=='call':
            n,args=a
            if n.startswith('Api.') and n[4:] in BINDINGS:
                b=BINDINGS[n[4:]]; params=[p[0] for p in b['args']]; result=b['return']; callee=b['native']
            elif n in self.methods:
                if n in EVENTS: self.error(l,'event handlers cannot be called directly')
                m=self.methods[n]; params=[t for t,_ in m.params]; result=m.result; callee='pc_method_'+n
            else: self.error(l,f'unknown method {n}')
            if len(args)!=len(params): self.error(l,f'{n} expects {len(params)} arguments')
            vals=[]
            for p,arg in zip(params,args):
                if p.startswith('out '):
                    if arg[0]!='out': self.error(l,'expected out variable')
                    t,v=self.lookup(arg[2],l); self.check(t,p[4:],l); vals.append('&'+v)
                else:
                    if arg[0]=='out': self.error(l,'unexpected out argument')
                    t,v=self.expression(arg); self.check(t,p,l); vals.append(self.temp(t,v))
            call=f'{callee}({", ".join(vals)})'
            if result=='void': self.emit(call+';'); return 'void',None
            return result,self.temp(result,call)
        self.error(l,f'unsupported expression {k}')
    def statements(self,body,scoped=False):
        oldscope=self.scope.copy(); oldlocals=self.locals.copy()
        for s in body:
            k,l,*a=s
            if k=='local':
                t,n,e=a
                if n in self.locals: self.error(l,f'local {n} is already declared')
                et,v=self.expression(e); self.check(et,t,l)
                cname=self.temp(t,v); self.scope[n]=(t,cname); self.locals.add(n)
            elif k=='assign':
                n,e=a; t,cname=self.lookup(n,l); et,v=self.expression(e); self.check(et,t,l); self.emit(f'{cname} = {v};')
            elif k=='expr':
                if a[0][0]!='call': self.error(l,'only calls can be used as expression statements')
                t,v=self.expression(a[0]);
                if t!='void': self.emit(f'(void){v};')
            elif k=='return':
                if a[0] is None: self.check('void',self.result,l); self.emit('return;')
                else:
                    if self.result=='void': self.error(l,'void methods cannot return an expression')
                    t,v=self.expression(a[0]); self.check(t,self.result,l); self.emit(f'return {v};')
            elif k in ('if','while'):
                if k=='while': self.emit('while (true) {'); self.indent+=1; self.loop+=1
                t,v=self.expression(a[0]); self.check(t,'bool',l); v=self.temp('bool',v)
                if k=='while': self.emit(f'if (!{v}) break;')
                else: self.emit(f'if ({v}) {{'); self.indent+=1
                self.statements(a[1],True); self.indent-=1; self.emit('}')
                if k=='while': self.loop-=1
                elif a[2]:
                    self.emit('else {'); self.indent+=1; self.statements(a[2],True); self.indent-=1; self.emit('}')
            elif k in ('break','continue'):
                if not self.loop: self.error(l,f'{k} outside loop')
                self.emit(k+';')
            else: self.error(l,f'unsupported statement {k}')
        if scoped: self.scope=oldscope; self.locals=oldlocals
    def signature(self,m):
        args=', '.join(f'{CT[t]} pc_arg_{n}' for t,n in m.params) or 'void'
        return f'static {CT[m.result]} pc_method_{m.name}({args})'
    def constant(self,e):
        if e[0]=='literal': return literal(e[2],e[1])
        if e[0]=='unary' and e[2] in ('-','+') and e[3][0]=='literal':
            t,v=literal(e[3][2],e[1]);
            if t in ('int','long','float','double'): return t,f'({e[2]}{v})'
        self.error(e[1],'static field initializer must be a single numeric or boolean literal')
    def generate(self):
        self.emit('/* Generated by Perlin C# AOT; do not edit. */'); self.emit('#include "perlin_cs.h"'); self.emit()
        for n,(t,e) in self.fields.items():
            et,v=self.constant(e); self.check(et,t,e[1]); self.emit(f'static {CT[t]} pc_field_{n} = {v};')
        for m in self.methods.values(): self.emit(self.signature(m)+';')
        self.emit()
        for m in self.methods.values():
            self.scope={n:(t,'pc_field_'+n) for n,(t,_) in self.fields.items()}
            self.scope.update({n:(t,'pc_arg_'+n) for t,n in m.params}); self.locals={n for _,n in m.params}; self.result=m.result
            self.emit(self.signature(m)+' {'); self.indent+=1
            for _,n in m.params: self.emit(f'(void)pc_arg_{n};')
            self.statements(m.body); self.indent-=1; self.emit('}'); self.emit()
        self.emit('static bool pc_enabled;')
        self.emit('void pc_enable(void) {'); self.indent+=1; self.emit('if (pc_enabled) return;'); self.emit('pc_enabled = true;'); self.emit('pc_method_OnEnable();'); self.indent-=1; self.emit('}')
        self.emit('void pc_disable(void) {'); self.indent+=1; self.emit('if (!pc_enabled) return;'); self.emit('pc_enabled = false;')
        if 'OnDisable' in self.methods: self.emit('pc_method_OnDisable();')
        self.indent-=1; self.emit('}')
        self.emit('uint32_t pc_subscriptions_word(uint32_t word) {'); self.indent+=1; self.emit('uint32_t bits = 0;')
        # Always receive load/unload, including when OnDisable is absent.
        for n,(_,sym,_,_) in EVENTS.items():
            if n in self.methods or n in ('OnEnable','OnDisable'):
                self.emit(f'if (word == PERLIN_EVENT_{sym} / 32u) bits |= UINT32_C(1) << (PERLIN_EVENT_{sym} % 32u);')
        self.emit('return bits;'); self.indent-=1; self.emit('}')
        self.emit('uint32_t pc_dispatch(uint32_t event, const void *data, uint32_t len) {'); self.indent+=1
        self.emit('if (event == PERLIN_EVENT_LOAD) { pc_enable(); return 0; }')
        self.emit('if (event == PERLIN_EVENT_UNLOAD) { pc_disable(); return 0; }')
        self.emit('if (!pc_enabled || (!data && len)) return 0;'); self.emit('if (!data) data = "";')
        self.emit('_Alignas(8) uint8_t scratch[4096];'); self.emit('perlin_arena a = perlin_arena_make(scratch, sizeof scratch);')
        self.emit('(void)a; (void)len;'); self.emit('switch (event) {'); self.indent+=1
        for n,(_,sym,struct,fields) in EVENTS.items():
            if n not in self.methods or struct is None: continue
            self.emit(f'case PERLIN_EVENT_{sym}: {{'); self.indent+=1
            self.emit(f'PerlinEvent{struct} e = {{0}};')
            self.emit(f'if (perlin_decode_event_{sym.lower()}(data, len, &e, &a) == 0) pc_method_{n}({", ".join("e."+f for f in fields)});')
            self.emit('break;'); self.indent-=1; self.emit('}')
        self.emit('default: break;'); self.indent-=1; self.emit('}'); self.emit('return 0;'); self.indent-=1; self.emit('}')
        return '\n'.join(self.lines)+'\n'

def compile_source(source):
    return Emitter(*Parser(source).parse()).generate()
