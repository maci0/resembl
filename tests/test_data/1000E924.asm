; ---- 1000E924 ----
?_1626:
    mov eax, dword [esp+10H]
    push ebx
    test eax, eax
    push edi
    jz ?_1627
    mov edi, eax
    jmp ?_1628
?_1627: mov eax, dword [esp+0CH]
    test eax, eax
    mov edi, eax
    jnz ?_1628
    mov edi, dword [esp+10H]
?_1628: mov cl, byte [ebp+14H]
    xor ebx, ebx
    test cl, cl
    lea eax, [ebp+15H]
    jbe ?_1636
    push esi
?_1629: movsx edx, byte [eax]
    movsx esi, byte [eax+1H]
    inc eax
    xor ecx, ecx
    inc eax
    mov cx, word [eax]
    add eax, 2
    add ecx, edi
    dec edx
    jz ?_1633
    dec edx
    jz ?_1631
    sub edx, 2
    jnz ?_1635
    test esi, esi
    jbe ?_1635
?_1630: mov edx, dword [eax]
    add eax, 4
    mov dword [ecx], edx
    add ecx, 4
    dec esi
    jnz ?_1630
    jmp ?_1635
?_1631: test esi, esi
    jbe ?_1635
?_1632: mov dx, word [eax]
    add eax, 2
    mov word [ecx], dx
    add ecx, 2
    dec esi
    jnz ?_1632
    jmp ?_1635
?_1633: test esi, esi
    jbe ?_1635
?_1634: mov dl, byte [eax]
    mov byte [ecx], dl
    inc ecx
    inc eax
    dec esi
    jnz ?_1634
?_1635: xor ecx, ecx
    inc ebx
    mov cl, byte [ebp+14H]
    cmp ebx, ecx
    jc ?_1629
    pop esi
?_1636: mov eax, dword [esp+1CH]
    pop edi
    test eax, eax
    pop ebx
    jz ?_1637
    mov byte [eax], 1
?_1637: xor eax, eax
    pop ebp
    add esp, 8
    ret
    nop
