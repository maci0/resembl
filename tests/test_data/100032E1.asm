; ---- 100032E1 ----
?_0245:
    cmp edx, 3
    jl ?_0246
    cmp byte [eax-3H], bl
    jnz ?_0246
    mov cl, byte [eax-2H]
    and cl, 0FFFFFFF8H
    cmp cl, 80
    jnz ?_0246
    mov al, 2
    pop ebx
    ret
