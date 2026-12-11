; ---- 10021040 ----
?_4358:
    cmp bl, 45
    mov dword [ebp-4H], esi
    jnz ?_4359
    or dword [ebp+14H], 02H
    jmp ?_4360
?_4359: cmp bl, 43
    jnz ?_4361
?_4360: mov bl, byte [esi]
    inc esi
    mov dword [ebp-4H], esi
?_4361: mov eax, dword [ebp+10H]
    test eax, eax
    jl ?_4386
    cmp eax, 1
    je ?_4386
    cmp eax, 36
    jg ?_4386
    push 16
    test eax, eax
    pop ecx
    jnz ?_4364
    cmp bl, 48
    jz ?_4362
    mov dword [ebp+10H], 10
    jmp ?_4366
?_4362: mov al, byte [esi]
    cmp al, 120
    jz ?_4363
    cmp al, 88
    jz ?_4363
    mov dword [ebp+10H], 8
    jmp ?_4366
?_4363: mov dword [ebp+10H], ecx
?_4364: cmp dword [ebp+10H], ecx
    jnz ?_4366
    cmp bl, 48
    jnz ?_4366
    mov al, byte [esi]
    cmp al, 120
    jz ?_4365
    cmp al, 88
    jnz ?_4366
?_4365: mov bl, byte [esi+1H]
    inc esi
    inc esi
    mov dword [ebp-4H], esi
?_4366: or eax, 0FFFFFFFFH
    xor edx, edx
    div dword [ebp+10H]
    mov edi, 259
    mov dword [ebp-0CH], eax
?_4367: cmp dword [?_5477], 1
    movzx esi, bl
    jle ?_4368
    push 4
    push esi
    call ?_4068
    pop ecx
    pop ecx
    jmp ?_4369
?_4368: mov eax, dword [?_5475]
    mov al, byte [eax+esi*2]
    and eax, 04H
?_4369: test eax, eax
    jz ?_4370
    movsx ecx, bl
    sub ecx, 48
    jmp ?_4373
?_4370: cmp dword [?_5477], 1
    jle ?_4371
    push edi
    push esi
    call ?_4068
    pop ecx
    pop ecx
    jmp ?_4372
?_4371: mov eax, dword [?_5475]
    mov ax, word [eax+esi*2]
    and eax, edi
?_4372: test eax, eax
    jz ?_4377
    movsx eax, bl
    push eax
    call ?_3235
    pop ecx
    mov ecx, eax
    sub ecx, 55
?_4373: cmp ecx, dword [ebp+10H]
    jnc ?_4377
    mov esi, dword [ebp-8H]
    or dword [ebp+14H], 08H
    cmp esi, dword [ebp-0CH]
    jc ?_4375
    jnz ?_4374
    or eax, 0FFFFFFFFH
    xor edx, edx
    div dword [ebp+10H]
    cmp ecx, edx
    jbe ?_4375
?_4374: or dword [ebp+14H], 04H
    jmp ?_4376
?_4375: imul esi, dword [ebp+10H]
    add esi, ecx
    mov dword [ebp-8H], esi
?_4376: mov eax, dword [ebp-4H]
    inc dword [ebp-4H]
    mov bl, byte [eax]
    jmp ?_4367
?_4377: mov eax, dword [ebp+14H]
    dec dword [ebp-4H]
    mov ebx, dword [ebp+0CH]
    test al, 08H
    jnz ?_4379
    test ebx, ebx
    jz ?_4378
    mov eax, dword [ebp+8H]
    mov dword [ebp-4H], eax
?_4378: and dword [ebp-8H], 00H
    jmp ?_4383
?_4379: test al, 04H
    mov esi, 2147483647
    jnz ?_4381
    test al, 01H
    jnz ?_4383
    and eax, 02H
    jz ?_4380
    cmp dword [ebp-8H], -2147483648
    ja ?_4381
?_4380: test eax, eax
    jnz ?_4383
    cmp dword [ebp-8H], esi
    jbe ?_4383
?_4381: call ?_3107
    test byte [ebp+14H], 01H
    mov dword [eax], 34
    jz ?_4382
    or dword [ebp-8H], 0FFFFFFFFH
    jmp ?_4383
?_4382: mov eax, dword [ebp+14H]
    and al, 02H
    neg al
    sbb eax, eax
    neg eax
    add eax, esi
    mov dword [ebp-8H], eax
?_4383: test ebx, ebx
    jz ?_4384
    mov eax, dword [ebp-4H]
    mov dword [ebx], eax
?_4384: test byte [ebp+14H], 02H
    jz ?_4385
    mov eax, dword [ebp-8H]
    neg eax
    mov dword [ebp-8H], eax
?_4385: mov eax, dword [ebp-8H]
    jmp ?_4388
?_4386: mov eax, dword [ebp+0CH]
    test eax, eax
    jz ?_4387
    mov dword [eax], edi
?_4387: xor eax, eax
?_4388: pop edi
    pop esi
    pop ebx
    leave
    ret
    int 3
    int 3
    int 3
