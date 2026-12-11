; ---- 1000A340 ----
?_1065:
    push esi
    mov esi, dword [esp+8H]
    push edi
    test byte [esi], 0FFFFFF80H
    jne ?_1072
    mov ax, word [esi+14AH]
    mov edi, dword [imp_WS2_32_Ordinal_16]
    cmp ax, 3
    jnc ?_1067
    and eax, 0FFFFH
    mov ecx, 3
    sub ecx, eax
    push 0
    lea edx, [eax+esi+18H]
    mov eax, dword [esi+14H]
    push ecx
    push edx
    push eax
    call edi
    test eax, eax
    jnz ?_1066
    call near [imp_GetTickCount]
    cmp dword [esi+150H], eax
    jnc ?_1072
    push 1
    push ?_5225
    push 1322
    push ?_5209
    call ?_0267
    push esi
    call ?_1064
    add esp, 20
    or eax, 0FFFFFFFFH
    pop edi
    pop esi
    ret
?_1066: cmp eax, -1
    jnz ?_1068
    jmp ?_1070
?_1067: mov eax, dword [esp+0CH]
?_1068: add word [esi+14AH], ax
    mov ax, word [esi+14AH]
    cmp ax, 3
    jc ?_1072
    xor ecx, ecx
    and eax, 0FFFFH
    mov cx, word [esi+19H]
    push 0
    sub ecx, eax
    lea edx, [eax+esi+18H]
    mov eax, dword [esi+14H]
    push ecx
    push edx
    push eax
    call edi
    test eax, eax
    jnz ?_1069
    call near [imp_GetTickCount]
    cmp dword [esi+150H], eax
    jnc ?_1072
    push 1
    push ?_5225
    push 1362
    push ?_5209
    call ?_0267
    push esi
    call ?_1064
    add esp, 20
    or eax, 0FFFFFFFFH
    pop edi
    pop esi
    ret
?_1069: cmp eax, -1
    jnz ?_1071
?_1070: call near [imp_WS2_32_Ordinal_111]
    cmp eax, 10035
    jz ?_1072
    push eax
    call ?_1138
    push esi
    call ?_1064
    add esp, 8
    or eax, 0FFFFFFFFH
    pop edi
    pop esi
    ret
?_1071: add word [esi+14AH], ax
    call near [imp_GetTickCount]
    mov cx, word [esi+14AH]
    add eax, 300000
    cmp cx, word [esi+19H]
    mov dword [esi+150H], eax
    jnz ?_1072
    mov eax, dword [esi]
    mov word [esi+14AH], 0
    or al, 0FFFFFF80H
    mov dword [esi], eax
?_1072: pop edi
    xor eax, eax
    pop esi
    ret
