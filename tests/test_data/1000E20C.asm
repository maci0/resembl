; ---- 1000E20C ----
?_1561:
    mov edx, dword [?_5693]
    xor eax, eax
    mov ax, word [ebp+14H]
    mov ebx, dword [ebp+16H]
    mov ecx, eax
    mov dword [esp+18H], ebx
    shl ecx, 6
    add edx, ecx
    mov dword [esp+18H], 4
    add eax, edx
    mov dword [esp+14H], eax
    lea edi, [eax+26H]
?_1562: mov ax, word [edi+8H]
    test ax, ax
    jz ?_1564
    and eax, 0FFFFH
    push eax
    mov eax, dword [esp+14H]
    push 0
    push 1
    mov ecx, dword [eax+14H]
    push ecx
    call ?_2482
    mov esi, eax
    add esp, 16
    test esi, esi
    jz ?_1563
    mov edx, dword [esp+10H]
    push esi
    push edx
    call ?_2978
    xor ecx, ecx
    add esp, 8
    mov cx, word [edi]
    cdq
    idiv ecx
    cmp ebx, eax
    jl ?_1564
    mov edx, dword [esp+10H]
    push esi
    push edx
    call ?_2978
    xor ecx, ecx
    add esp, 8
    mov cx, word [edi]
    cdq
    idiv ecx
    mov ebx, eax
    jmp ?_1564
?_1563: xor ebx, ebx
?_1564: mov eax, dword [esp+18H]
    add edi, 2
    dec eax
    mov dword [esp+18H], eax
    jnz ?_1562
    mov esi, dword [esp+14H]
    xor edx, edx
    mov ecx, dword [esp+10H]
    xor eax, eax
    mov dx, word [esi+36H]
    mov ax, word [ebp+14H]
    imul edx, ebx
    push edx
    push eax
    push ecx
    mov dword [esp+24H], ebx
    call ?_2983
    xor ecx, ecx
    add esp, 12
    mov cx, word [esi+36H]
    cdq
    idiv ecx
    cmp ebx, eax
    jl ?_1565
    mov ebx, eax
    mov dword [esp+18H], ebx
?_1565: test ebx, ebx
    jnz ?_1566
    push 1
    push ?_5302
    push 12213
    jmp ?_1571
?_1566: mov edx, dword [esp+14H]
    xor ebp, ebp
    lea edi, [edx+2EH]
?_1567: mov ax, word [edi]
    test ax, ax
    je ?_1569
    and eax, 0FFFFH
    push eax
    mov eax, dword [esp+14H]
    push 0
    push 1
    mov ecx, dword [eax+14H]
    push ecx
    call ?_2482
    mov esi, eax
    add esp, 16
    test esi, esi
    je ?_1570
    xor edx, edx
    mov eax, dword [esi+0EH]
    mov dx, word [edi-8H]
    xor ecx, ecx
    imul edx, ebx
    sub eax, edx
    mov dword [esi+0EH], eax
    mov cl, byte [?_5532]
    xor eax, eax
    mov ax, word [edi]
    push eax
    push ecx
    call ?_2458
    add esp, 8
    test eax, eax
    jz ?_1568
    mov ecx, dword [esp+14H]
    xor edx, edx
    mov dx, word [ecx+36H]
    mov ecx, dword [eax+14H]
    imul edx, ebx
    add ecx, edx
    mov dword [eax+14H], ecx
?_1568: mov eax, dword [esi+0EH]
    test eax, eax
    jnz ?_1569
    mov eax, dword [esp+10H]
    xor edx, edx
    mov dx, word [edi]
    add eax, 20
    push edx
    push eax
    call ?_2502
    add esp, 8
?_1569: inc ebp
    add edi, 2
    cmp ebp, 4
    jl ?_1567
    mov ebp, dword [esp+24H]
    mov edx, dword [esp+10H]
    xor ecx, ecx
    mov cx, word [ebp+14H]
    mov eax, dword [edx+14H]
    push ecx
    push 0
    push 1
    push eax
    call ?_2482
    mov esi, eax
    add esp, 16
    test esi, esi
    jz ?_1573
    mov edx, dword [esp+14H]
    xor ecx, ecx
    mov eax, dword [esi+0EH]
    mov cx, word [edx+36H]
    imul ecx, ebx
    add eax, ecx
    mov dword [esi+0EH], eax
    jmp ?_1580
?_1570: push 1
    push ?_5301
    push 12253
?_1571: push ?_5260
    call ?_0267
    mov eax, dword [esp+38H]
    add esp, 16
    test eax, eax
    jz ?_1572
    mov byte [eax+1H], 8
?_1572: pop edi
    pop esi
    pop ebp
    mov eax, 1
    pop ebx
    add esp, 16
    ret
?_1573: mov edi, dword [esp+14H]
    xor eax, eax
    mov edx, dword [esp+10H]
    xor ecx, ecx
    mov ax, word [edi+36H]
    mov cx, word [ebp+14H]
    imul eax, ebx
    push eax
    mov eax, dword [edx+2H]
    push ecx
    push eax
    call ?_2524
    mov esi, eax
    add esp, 12
    test esi, esi
    jnz ?_1575
    mov eax, dword [esp+28H]
    test eax, eax
    jz ?_1574
    mov byte [eax+1H], 6
?_1574: pop edi
    pop esi
    pop ebp
    mov eax, 1
    pop ebx
    add esp, 16
    ret
?_1575: mov ecx, dword [esp+10H]
    cmp word [ecx], 42
    jnz ?_1576
    inc dword [esi+0EH]
?_1576: mov al, byte [edi]
    cmp al, 23
    jz ?_1577
    cmp al, 37
    jnz ?_1580
?_1577: mov edx, dword [esp+10H]
    mov ax, word [edx]
    cmp ax, 42
    jz ?_1578
    cmp ax, 278
    jnz ?_1580
?_1578: mov eax, dword [esp+1CH]
    mov al, byte [eax+2H]
    cmp al, 6
    jz ?_1579
    cmp al, 7
    jnz ?_1580
?_1579: mov dword [esi+1CH], 4
?_1580: xor ecx, ecx
    push 100
    mov cx, word [ebp+14H]
    push ecx
    call ?_2933
    fimul dword [esp+20H]
    call ?_3298
    mov edx, dword [esp+18H]
    mov edi, eax
    push edx
    call ?_2963
    add esp, 12
    test eax, eax
    jz ?_1581
    add dword [eax+4DH], edi
?_1581: xor eax, eax
    xor ecx, ecx
    mov ax, word [ebp+14H]
    mov cl, byte [?_5532]
    push eax
    push ecx
    call ?_2458
    add esp, 8
    test eax, eax
    jz ?_1582
    mov ecx, dword [esp+14H]
    xor edx, edx
    mov dx, word [ecx+36H]
    mov ecx, dword [eax+10H]
    imul edx, ebx
    add ecx, edx
    mov dword [eax+10H], ecx
?_1582: mov edx, dword [esp+1CH]
    push edx
    call ?_2821
    add esp, 4
    test eax, eax
    jz ?_1583
    add dword [eax+24H], edi
?_1583: mov eax, dword [esp+28H]
    test eax, eax
    jz ?_1584
    mov byte [eax], 1
    mov ecx, dword [ebp+10H]
    cmp ecx, -1
    jz ?_1584
    mov byte [eax+1H], 3
    mov dword [eax+6H], esi
?_1584: pop edi
    pop esi
    pop ebp
    xor eax, eax
    pop ebx
    add esp, 16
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
    nop
