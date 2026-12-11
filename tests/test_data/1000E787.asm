; ---- 1000E787 ----
?_1610:
    xor edx, edx
    push edi
    mov dl, byte [esi+3H]
    add esi, 22
    mov ecx, edx
    lea edi, [eax+1CH]
    shl ecx, 4
    add ecx, edx
    shl ecx, 8
    add ecx, edx
    shl ecx, 4
    add ecx, edx
    mov edx, dword [eax+2H]
    mov eax, dword [esp+10H]
    lea ecx, [ecx+ecx*8]
    test eax, eax
    mov dword [?_5768+ecx*4], edx
    mov ecx, 7
    rep movsd
    movsw
    movsb
    pop edi
    jz ?_1611
    mov byte [eax], 1
?_1611: xor eax, eax
    pop esi
    ret
    nop
    nop
    nop
    nop
    nop
