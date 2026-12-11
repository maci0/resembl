; ---- 10003CF0 ----
?_0334:
    push ebx
    push esi
    mov esi, dword [esp+10H]
    push edi
    mov edi, dword [esp+10H]
    mov ebx, 4
?_0335: mov eax, esi
    push edi
    and eax, 0FFH
    push eax
    call ?_3185
    add esp, 8
    shr esi, 8
    dec ebx
    jnz ?_0335
    pop edi
    pop esi
    pop ebx
    ret
    nop
    nop
    nop
    nop
    nop
?_0336: mov eax, dword [esp+0CH]
    push esi
    mov esi, dword [esp+8H]
    push edi
    test eax, eax
    jz ?_0337
    mov ecx, dword [esi+3CH]
    mov dword [eax], ecx
?_0337: mov eax, dword [esi]
    mov edi, dword [esp+10H]
    cmp eax, 4
    jz ?_0338
    cmp eax, 5
    jnz ?_0339
?_0338: mov edx, dword [esi+0CH]
    mov eax, dword [edi+28H]
    push edx
    push eax
    call near [edi+24H]
    add esp, 8
?_0339: cmp dword [esi], 6
    jnz ?_0340
    mov ecx, dword [esi+4H]
    push edi
    push ecx
    call ?_0497
    add esp, 8
?_0340: mov eax, dword [esi+28H]
    mov dword [esi], 0
    mov dword [esi+34H], eax
    mov dword [esi+30H], eax
    mov eax, dword [esi+38H]
    mov dword [esi+1CH], 0
    test eax, eax
    mov dword [esi+20H], 0
    jz ?_0341
    push 0
    push 0
    push 0
    call eax
    mov dword [esi+3CH], eax
    add esp, 12
    mov dword [edi+30H], eax
?_0341: pop edi
    pop esi
    ret
    nop
    nop
    nop
    nop
    nop
?_0342: push ebx
    push esi
    push edi
    mov edi, dword [esp+10H]
    push 64
    push 1
    mov eax, dword [edi+28H]
    push eax
    call near [edi+20H]
    mov esi, eax
    add esp, 12
    test esi, esi
    jnz ?_0343
    pop edi
    pop esi
    pop ebx
    ret
