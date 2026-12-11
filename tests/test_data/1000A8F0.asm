; ---- 1000A8F0 ----
?_1105:
    push ebx
    push ebp
    mov ebp, dword [esp+0CH]
    mov ebx, dword [ebp+2641F8H]
    test ebx, ebx
    jnz ?_1106
    push 1
    push ?_5231
    push 1649
    push ?_5209
    call ?_0267
    add esp, 16
    or eax, 0FFFFFFFFH
    pop ebp
    pop ebx
    ret
