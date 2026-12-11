; ---- 100057B1 ----
?_0529:
    mov eax, 4294967294
    pop esi
    ret
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
?_0530: mov eax, dword [esp+0CH]
    push esi
    push edi
    xor edi, edi
    cmp eax, edi
    je ?_0538
    mov al, byte [eax]
    mov cl, byte [?_5057]
    cmp al, cl
    jne ?_0538
    cmp dword [esp+18H], 56
    jne ?_0538
    mov esi, dword [esp+0CH]
    cmp esi, edi
    jnz ?_0531
    pop edi
    mov eax, 4294967294
    pop esi
    ret
?_0531: mov eax, dword [esi+20H]
    mov dword [esi+18H], edi
    cmp eax, edi
    jnz ?_0532
    mov dword [esi+20H], ?_0950
    mov dword [esi+28H], edi
?_0532: cmp dword [esi+24H], edi
    jnz ?_0533
    mov dword [esi+24H], ?_0951
?_0533: mov ecx, dword [esi+28H]
    push 24
    push 1
    push ecx
    call near [esi+20H]
    add esp, 12
    cmp eax, edi
    mov dword [esi+1CH], eax
    jnz ?_0534
    pop edi
    mov eax, 4294967292
    pop esi
    ret
?_0534: mov ecx, dword [esp+10H]
    mov dword [eax+14H], edi
    mov edx, dword [esi+1CH]
    cmp ecx, edi
    mov dword [edx+0CH], edi
    jge ?_0535
    mov eax, dword [esi+1CH]
    neg ecx
    mov dword [eax+0CH], 1
?_0535: cmp ecx, 8
    jl ?_0537
    cmp ecx, 15
    jg ?_0537
    mov edx, dword [esi+1CH]
    mov eax, 1
    shl eax, cl
    mov dword [edx+10H], ecx
    mov ecx, dword [esi+1CH]
    mov edx, dword [ecx+0CH]
    neg edx
    sbb edx, edx
    push eax
    not edx
    and edx, ?_0001
    push edx
    push esi
    call ?_0342
    mov ecx, dword [esi+1CH]
    add esp, 12
    mov dword [ecx+14H], eax
    mov edx, dword [esi+1CH]
    push esi
    cmp dword [edx+14H], edi
    jnz ?_0536
    call ?_0527
    add esp, 4
    mov eax, 4294967292
    pop edi
    pop esi
    ret
?_0536: call ?_0525
    add esp, 4
    xor eax, eax
    pop edi
    pop esi
    ret
?_0537: push esi
    call ?_0527
    add esp, 4
    mov eax, 4294967294
    pop edi
    pop esi
    ret
