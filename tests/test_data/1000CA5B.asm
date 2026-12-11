; ---- 1000CA5B ----
?_1386:
    test ebx, ebx
    jz ?_1383
    mov byte [edi], 1
    mov cl, byte [edi]
    cmp cl, 6
    mov eax, edi
    jz ?_1388
?_1387: mov eax, dword [eax+95H]
    cmp byte [eax], 6
    jnz ?_1387
?_1388: pop edi
    mov byte [eax], 1
    pop esi
    mov eax, 1
    pop ebx
    ret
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
?_1389: mov eax, dword [esp+8H]
    cmp eax, -2
    jnz ?_1390
    mov eax, dword [esp+4H]
    xor ecx, ecx
    mov cl, byte [eax+3H]
    mov eax, ecx
    shl eax, 4
    add eax, ecx
    shl eax, 8
    add eax, ecx
    shl eax, 4
    add eax, ecx
    lea ecx, [eax+eax*8]
    mov eax, dword [?_5766+ecx*4]
    ret
