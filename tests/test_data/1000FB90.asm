; ---- 1000FB90 ----
?_1793:
    xor edx, edx
    mov dl, byte [esi+3H]
    mov ecx, edx
    shl ecx, 4
    add ecx, edx
    shl ecx, 8
    add ecx, edx
    shl ecx, 4
    add ecx, edx
    mov edx, dword [eax+1H]
    lea ecx, [ecx+ecx*8]
    mov dword [?_5767+ecx*4], edx
    mov ecx, dword [esp+0CH]
    test ecx, ecx
    jz ?_1794
    mov byte [ecx], 1
    mov byte [ecx+1H], 2
    mov dword [ecx+6H], eax
?_1794: xor eax, eax
    pop esi
    ret
    nop
    nop
    nop
    nop
    nop
    nop
    nop
