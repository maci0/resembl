; ---- 100032FA ----
?_0246:
    cmp edx, 7
    jl ?_0247
    cmp byte [eax-7H], bl
    jnz ?_0247
    mov dl, byte [eax-6H]
    and dl, 0FFFFFFF8H
    cmp dl, -112
    jnz ?_0247
    mov al, 2
    pop ebx
    ret
