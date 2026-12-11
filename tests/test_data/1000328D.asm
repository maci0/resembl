; ---- 1000328D ----
?_0241:
    or bl, 0FFFFFFFFH
    cmp edx, 3
    jl ?_0242
    cmp byte [eax-3H], bl
    jnz ?_0242
    cmp byte [eax-2H], 20
    jnz ?_0242
    mov al, 2
    pop ebx
    ret
