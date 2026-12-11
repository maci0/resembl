; ---- 10003B84 ----
?_0319:
    pop edi
    pop esi
    pop ebp
    mov eax, 4294967294
    pop ebx
    pop ecx
    ret
    nop
?_0320: push ebx
    push esi
    mov esi, dword [esp+0CH]
    xor ebx, ebx
    test esi, esi
    push edi
    je ?_0328
    cmp byte [esi+5CH], 119
    jne ?_0328
    mov dword [esi+4H], ebx
?_0321: mov eax, dword [esi+10H]
    mov edi, 16384
    sub edi, eax
    jz ?_0322
    mov eax, dword [esi+40H]
    mov ecx, dword [esi+48H]
    push eax
    push edi
    push 1
    push ecx
    call ?_3126
    add esp, 16
    cmp eax, edi
    jnz ?_0326
    mov edx, dword [esi+48H]
    mov dword [esi+10H], 16384
    mov dword [esi+0CH], edx
?_0322: test ebx, ebx
    jnz ?_0327
    mov eax, dword [esp+14H]
    push eax
    push esi
    call ?_0030
    add esp, 8
    mov dword [esi+38H], eax
    test edi, edi
    jnz ?_0323
    cmp eax, -5
    jnz ?_0323
    mov dword [esi+38H], edi
?_0323: mov eax, dword [esi+10H]
    test eax, eax
    jnz ?_0324
    cmp dword [esi+38H], 1
    jz ?_0324
    xor ebx, ebx
    jmp ?_0325
?_0324: mov ebx, 1
?_0325: mov eax, dword [esi+38H]
    test eax, eax
    jz ?_0321
    cmp eax, 1
    jnz ?_0327
    jmp ?_0321
?_0326: or eax, 0FFFFFFFFH
    pop edi
    mov dword [esi+38H], eax
    pop esi
    pop ebx
    ret
?_0327: mov esi, dword [esi+38H]
    pop edi
    mov eax, esi
    dec eax
    neg eax
    sbb eax, eax
    and eax, esi
    pop esi
    pop ebx
    ret
