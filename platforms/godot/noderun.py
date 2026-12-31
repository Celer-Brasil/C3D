"""Rodar o Node tolerando travas e quedas do V8 sem esconder erros de validacao.

O V8 do Node 24.24.0 cai ou trava nas threads de segundo plano (gdb:
PipelineCompilationJob::ExecuteJobImpl -> InliningPhase -> UnlockSlow, o
absl::Mutex do TurboFan). Em 30 execucoes do lint.js do CelerOS o Node concluiu
10: 19 SIGSEGV e 1 trava. Tirar so o JIT nao basta, as threads de parsing,
compilacao e GC continuam: --jitless concluiu 17 e --v8-pool-size=0 concluiu 1.
Sem nenhuma thread de fundo, --single-threaded concluiu as 30. Por isso um
sinal ou um tempo esgotado repetem primeiro com --single-threaded e depois
tambem sem o JIT. Depois da primeira queda o processo comeca todas as chamadas
por ele: o defeito e do executavel, nao do script. A saida diferente de zero do
proprio script volta intacta: um erro de validacao nunca e repetido nem suprimido.
"""

import os
import subprocess
import sys

TIMEOUT = 30
FALLBACKS = [[], ["--single-threaded"], ["--single-threaded", "--jitless"]]
# Vira True na primeira queda do node deste processo.
STABLE = False


def command():
    return os.environ.get("C3D_NODE", "node")


def run_node(args, *, timeout=TIMEOUT, input=None, env=None, stable=False):
    """Devolve CompletedProcess com stdout e stderr capturados, ou None se a
    ultima tentativa tambem travar. stable ja comeca sem as threads de fundo."""
    global STABLE
    base = command()
    attempts = FALLBACKS[1:] if stable or STABLE else FALLBACKS
    result, reason = None, ""
    for index, flags in enumerate(attempts):
        last = index == len(attempts) - 1
        cmd = [base, *flags, *map(str, args)]
        # A repeticao interpreta o JS e roda com a maquina ocupada: dar o dobro.
        limit = timeout * (1 if index == 0 else 2)
        try:
            result = subprocess.run(cmd, input=input, text=True, timeout=limit, env=env,
                                    stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        except subprocess.TimeoutExpired:
            result, reason = None, f"sem resposta em {limit} s"
        else:
            if result.returncode >= 0:
                return result
            reason = f"sinal {-result.returncode}"
        if not last:
            if not STABLE:
                STABLE = True
                if not flags:
                    print("C3D: este Node cai nas threads de fundo do V8; as chamadas seguintes comecam com --single-threaded.",
                          file=sys.stderr)
            print(f"C3D: Node encerrou ({reason}). Repetindo com {' '.join(attempts[index + 1])}.", file=sys.stderr)
    if result is None:
        raise subprocess.TimeoutExpired(cmd, limit)
    return result


def node(args, *, timeout=TIMEOUT, input=None, env=None, stable=False):
    """Como subprocess.run(check=True): imprime a saida e levanta se o script falhar."""
    result = run_node(args, timeout=timeout, input=input, env=env, stable=stable)
    sys.stdout.write(result.stdout)
    sys.stderr.write(result.stderr)
    sys.stdout.flush()
    sys.stderr.flush()
    result.check_returncode()
    return result
