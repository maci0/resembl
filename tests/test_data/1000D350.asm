; ---- 1000D350 ----
?_1468:
    mov eax, dword [?_5380]
    push esi
    mov esi, dword [esp+8H]
    push edi
    mov dword [esi+10H], eax
    mov eax, dword [esi+16H]
    cmp eax, -1
    jnz ?_1471
    mov edx, 65535
?_1469: mov cl, byte [esi+14H]
    push edx
    push ecx
    call ?_2657
    add esp, 8
    test eax, eax
    jne ?_1475
    push 1
    push ?_5280
    push 10263
?_1470: push ?_5260
    call ?_0267
    add esp, 16
    mov eax, 1
    pop edi
    pop esi
    ret
?_1471: push eax
    push esi
    call ?_1389
    add esp, 8
    mov dword [esi+16H], eax
    xor edx, edx
    mov edi, 65535
?_1472: mov ecx, edx
    and ecx, edi
    lea ecx, [ecx+ecx*2]
    lea ecx, [ecx+ecx*4]
    lea ecx, [ecx+ecx*8]
    shl ecx, 2
    cmp word [?_5632+ecx], di
    jz ?_1473
    cmp dword [?_5634+ecx], eax
    jz ?_1474
?_1473: inc edx
    cmp dx, 768
    jc ?_1472
    push 1
    push ?_5279
    push 10251
    jmp ?_1470
?_1474:
    cmp dx, 768
    jc ?_1469
    push 1
    push ?_5279
    push 10251
    jmp ?_1470
