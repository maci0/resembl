; ---- 1000A9A0 ----
?_1110:
    push ebx
    push ebp
    mov ebp, dword [esp+0CH]
    mov ebx, dword [ebp+2641FCH]
    test ebx, ebx
    jnz ?_1111
    push 1
    push ?_5231
    push 1712
    push ?_5209
    call ?_0267
    add esp, 16
    or eax, 0FFFFFFFFH
    pop ebp
    pop ebx
    ret
