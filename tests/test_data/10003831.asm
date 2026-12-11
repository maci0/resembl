; ---- 10003831 ----
?_0288:
    mov eax, dword [esi+4H]
    test eax, eax
    jnz ?_0290
    call ?_3107
    mov dword [eax], 0
    mov eax, dword [esi+40H]
    mov ecx, dword [esi+44H]
    push eax
    push 16384
    push 1
    push ecx
    call ?_3143
    add esp, 16
    mov dword [esi+4H], eax
    test eax, eax
    jnz ?_0289
    mov edx, dword [esi+40H]
    mov dword [esi+3CH], 1
    or eax, 0FFFFFFFFH
    test byte [edx+0CH], 20H
    jz ?_0291
    mov dword [esi+38H], eax
    pop esi
    ret
?_0289: mov eax, dword [esi+44H]
    mov dword [esi], eax
?_0290: mov eax, dword [esi+4H]
    xor ecx, ecx
    dec eax
    mov dword [esi+4H], eax
    mov eax, dword [esi]
    mov cl, byte [eax]
    inc eax
    mov dword [esi], eax
    mov eax, ecx
?_0291: pop esi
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
?_0292: push esi
    mov esi, dword [esp+8H]
    push edi
    xor edi, edi
    test esi, esi
    jnz ?_0293
    pop edi
    mov eax, 4294967294
    pop esi
    ret
