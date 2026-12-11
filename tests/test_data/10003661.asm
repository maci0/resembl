; ---- 10003661 ----
?_0268:
    mov al, byte [?_5512]
    test al, 01H
    jz ?_0271
    mov ecx, dword [esp+8H]
    mov edx, dword [esp+4H]
    test al, 20H
    mov eax, dword [esp+0CH]
    push eax
    push ecx
    push edx
    jz ?_0269
    call near [imp_timeGetTime]
    push eax
    push ?_5113
    push ?_5787
    call ?_3039
    add esp, 24
    jmp ?_0270
?_0269: push ?_5112
    push ?_5787
    call ?_3039
    add esp, 20
?_0270: mov eax, dword [esp+10H]
    mov ecx, dword [?_5512]
    push eax
    push ecx
    push ?_5787
    call ?_0154
    add esp, 12
?_0271: ret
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
?_0272: push ebx
    push esi
    mov esi, dword [esp+0CH]
    push edi
    xor ebx, ebx
    mov edi, ?_5114
?_0273: push esi
    call ?_0287
    mov ecx, dword [edi]
    add esp, 4
    cmp eax, ecx
    jne ?_0283
    add edi, 4
    inc ebx
    cmp edi, ?_5115
    jc ?_0273
    push esi
    call ?_0287
    push esi
    mov edi, eax
    call ?_0287
    add esp, 8
    cmp edi, 8
    mov ebx, eax
    jne ?_0286
    test bl, 0FFFFFFE0H
    jne ?_0286
    mov edi, 6
?_0274: push esi
    call ?_0287
    add esp, 4
    dec edi
    jnz ?_0274
    test bl, 04H
    jz ?_0276
    push esi
    call ?_0287
    push esi
    mov edi, eax
    call ?_0287
    shl eax, 8
    add edi, eax
    add esp, 8
    mov ecx, edi
    dec edi
    test ecx, ecx
    jz ?_0276
?_0275: push esi
    call ?_0287
    add esp, 4
    cmp eax, -1
    jz ?_0276
    mov edx, edi
    dec edi
    test edx, edx
    jnz ?_0275
?_0276: test bl, 08H
    jz ?_0278
    push esi
    call ?_0287
    add esp, 4
    test eax, eax
    jz ?_0278
?_0277: cmp eax, -1
    jz ?_0278
    push esi
    call ?_0287
    add esp, 4
    test eax, eax
    jnz ?_0277
?_0278: test bl, 10H
    jz ?_0280
    push esi
    call ?_0287
    add esp, 4
    test eax, eax
    jz ?_0280
?_0279: cmp eax, -1
    jz ?_0280
    push esi
    call ?_0287
    add esp, 4
    test eax, eax
    jnz ?_0279
?_0280: test bl, 02H
    jz ?_0282
    mov edi, 2
?_0281: push esi
    call ?_0287
    add esp, 4
    dec edi
    jnz ?_0281
?_0282: mov eax, dword [esi+3CH]
    pop edi
    neg eax
    sbb eax, eax
    and al, 0FFFFFFFDH
    mov dword [esi+38H], eax
    pop esi
    pop ebx
    ret
?_0283: test ebx, ebx
    jz ?_0284
    mov edx, dword [esi+4H]
    mov ecx, dword [esi]
    inc edx
    dec ecx
    mov dword [esi+4H], edx
    mov dword [esi], ecx
?_0284: cmp eax, -1
    jz ?_0285
    mov ecx, dword [esi+4H]
    mov eax, dword [esi]
    inc ecx
    dec eax
    mov dword [esi+4H], ecx
    mov dword [esi], eax
    mov dword [esi+58H], 1
?_0285: mov ecx, dword [esi+4H]
    xor eax, eax
    test ecx, ecx
    sete al
    mov dword [esi+38H], eax
    pop edi
    pop esi
    pop ebx
    ret
