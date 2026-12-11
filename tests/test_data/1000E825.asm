; ---- 1000E825 ----
?_1613:
    mov eax, dword [esp+14H]
    push ebx
    test eax, eax
    push edi
    mov dword [ebp+10H], esi
    jz ?_1614
    mov edi, eax
    jmp ?_1615
?_1614: mov eax, dword [esp+10H]
    test eax, eax
    mov edi, eax
    jnz ?_1615
    mov edi, dword [esp+14H]
?_1615: mov cl, byte [ebp+14H]
    xor ebx, ebx
    test cl, cl
    lea eax, [ebp+15H]
    jbe ?_1623
?_1616: movsx edx, byte [eax]
    movsx esi, byte [eax+1H]
    inc eax
    xor ecx, ecx
    inc eax
    mov cx, word [eax]
    add eax, 2
    add ecx, edi
    dec edx
    jz ?_1620
    dec edx
    jz ?_1618
    sub edx, 2
    jnz ?_1622
    test esi, esi
    jbe ?_1622
?_1617: mov edx, dword [eax]
    add eax, 4
    add dword [ecx], edx
    add ecx, 4
    dec esi
    jnz ?_1617
    jmp ?_1622
?_1618: test esi, esi
    jbe ?_1622
?_1619: mov dx, word [eax]
    add eax, 2
    add word [ecx], dx
    add ecx, 2
    dec esi
    jnz ?_1619
    jmp ?_1622
?_1620: test esi, esi
    jbe ?_1622
?_1621: mov dl, byte [eax]
    add byte [ecx], dl
    inc eax
    inc ecx
    dec esi
    jnz ?_1621
?_1622: xor ecx, ecx
    inc ebx
    mov cl, byte [ebp+14H]
    cmp ebx, ecx
    jc ?_1616
?_1623: mov eax, dword [esp+20H]
    pop edi
    test eax, eax
    pop ebx
    jz ?_1624
    mov byte [eax], 1
?_1624: pop esi
    xor eax, eax
    pop ebp
    add esp, 8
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
