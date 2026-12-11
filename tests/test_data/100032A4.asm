; ---- 100032A4 ----
?_0242:
    cmp edx, 6
    jl ?_0243
    cmp byte [eax-6H], bl
    jnz ?_0243
    cmp byte [eax-5H], 21
    jnz ?_0243
    mov al, 2
    pop ebx
    ret
