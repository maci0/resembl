; ---- 1000F480 ----
?_1737:
    sub esp, 8
    push ebp
    push esi
    push edi
    mov edi, dword [esp+18H]
    mov eax, dword [edi+10H]
    push eax
    push 1
    push 1
    call ?_2609
    mov esi, eax
    add esp, 12
    test esi, esi
    jnz ?_1738
    push 1
    push ?_5323
    push 18910
    jmp ?_1740
?_1738: mov ecx, dword [edi+14H]
    push ecx
    call ?_2817
    mov ebp, eax
    add esp, 4
    test ebp, ebp
    jnz ?_1739
    cmp dword [edi+14H], -1
    jz ?_1739
    push 1
    push ?_5322
    push 18924
    jmp ?_1740
?_1739: xor ecx, ecx
    mov cl, byte [esi]
    lea eax, [ecx+ecx*2]
    shl eax, 4
    add eax, ecx
    lea edx, [eax+eax*2]
    mov eax, dword [?_5668]
    add eax, ecx
    cmp byte [eax+edx*4], 1
    jnz ?_1742
    lea edx, [esp+0CH]
    push edx
    push ecx
    call ?_2341
    mov al, byte [esi+65H]
    xor cx, cx
    mov cl, al
    add esp, 8
    cmp cx, word [esp+0CH]
    jc ?_1741
    push 1
    push ?_5321
    push 18952
?_1740: push ?_5260
    call ?_0267
    add esp, 16
    mov eax, 1
    pop edi
    pop esi
    pop ebp
    add esp, 8
    ret
?_1741: inc al
    mov byte [esi+65H], al
?_1742: mov edx, dword [ebp+170H]
    test edx, edx
    jz ?_1743
    xor ecx, ecx
    mov edi, dword [?_5668]
    mov cl, byte [edx]
    add edi, ecx
    lea eax, [ecx+ecx*2]
    shl eax, 4
    add eax, ecx
    lea eax, [eax+eax*2]
    cmp byte [edi+eax*4], 1
    jnz ?_1743
    mov al, byte [edx+65H]
    test al, al
    jbe ?_1743
    dec al
    mov byte [edx+65H], al
?_1743: mov eax, dword [esp+1CH]
    mov dword [ebp+170H], esi
    test eax, eax
    jz ?_1744
    mov byte [eax], 1
    mov byte [eax+1H], 0
    mov dword [eax+6H], 0
?_1744: pop edi
    pop esi
    xor eax, eax
    pop ebp
    add esp, 8
    ret
    nop
