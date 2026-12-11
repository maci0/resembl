; ---- 1000D405 ----
?_1475:
    xor edx, edx
    mov dl, byte [esi+3H]
    mov ecx, edx
    shl ecx, 4
    add ecx, edx
    shl ecx, 8
    add ecx, edx
    shl ecx, 4
    add ecx, edx
    lea edx, [ecx+ecx*8]
    mov ecx, dword [eax+1H]
    mov dword [?_5767+edx*4], ecx
    mov dx, word [esi+1AH]
    mov word [eax+5AH], dx
    mov ecx, dword [esi+1CH]
    test ecx, ecx
    jz ?_1476
    add esi, 32
    lea edi, [eax+65H]
    mov ecx, 12
    rep movsd
?_1476: mov ecx, dword [esp+10H]
    test ecx, ecx
    jz ?_1477
    mov byte [ecx], 1
    mov byte [ecx+1H], 2
    mov dword [ecx+6H], eax
?_1477: pop edi
    pop esi
    xor eax, eax
    ret
    nop
    nop
    nop
    nop
    nop
