; ---- 1000D51D ----
?_1481:
    lea eax, [eax+eax*2]
    xor ecx, ecx
    mov cl, byte [esi+3H]
    lea eax, [eax+eax*4]
    lea edx, [eax+eax*8]
    mov eax, ecx
    shl eax, 4
    add eax, ecx
    shl eax, 8
    add eax, ecx
    shl eax, 4
    add eax, ecx
    shl edx, 2
    lea eax, [eax+eax*8]
    mov ecx, dword [?_5634+edx]
    mov dword [?_5766+eax*4], ecx
    mov eax, dword [esp+0CH]
    test eax, eax
    jz ?_1482
    lea edx, [?_5632+edx]
    mov byte [eax], 1
    mov byte [eax+1H], 1
    mov dword [eax+6H], edx
?_1482: xor eax, eax
    pop esi
    ret
    nop
    nop
    nop
    nop
    nop
