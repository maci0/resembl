; ---- 100032B8 ----
?_0243:
    cmp edx, 2
    jl ?_0245
    mov cl, byte [eax-2H]
    cmp cl, bl
    jnz ?_0245
    cmp byte [eax-1H], 64
    jnc ?_0244
    mov al, 2
    pop ebx
    ret
?_0244: cmp cl, bl
    jnz ?_0245
    mov cl, byte [eax-1H]
    and cl, 0FFFFFFF8H
    cmp cl, -48
    jnz ?_0245
    mov al, 2
    pop ebx
    ret
