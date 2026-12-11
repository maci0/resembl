; ---- 1000CAE8 ----
?_1391:
    cmp eax, -4
    jnz ?_1392
    mov edx, dword [esp+4H]
    xor ecx, ecx
    mov cl, byte [edx+3H]
    mov eax, ecx
    shl eax, 4
    add eax, ecx
    shl eax, 8
    add eax, ecx
    shl eax, 4
    add eax, ecx
    lea eax, [eax+eax*8]
    mov eax, dword [?_5768+eax*4]
?_1392: ret
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
