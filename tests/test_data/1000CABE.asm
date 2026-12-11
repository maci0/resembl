; ---- 1000CABE ----
?_1390:
    cmp eax, -3
    jnz ?_1391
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
    mov eax, dword [?_5767+eax*4]
    ret
