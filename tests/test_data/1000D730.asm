; ---- 1000D730 ----
?_1490:
    sub esp, 8
    xor eax, eax
    push esi
    mov esi, dword [esp+10H]
    mov ax, word [esi+10H]
    push eax
    push esi
    call ?_1389
    mov word [esi+10H], ax
    and eax, 0FFFFH
    lea ecx, [esp+10H]
    push eax
    lea edx, [esp+10H]
    push ecx
    lea eax, [esp+20H]
    push edx
    push eax
    call ?_2425
    add esp, 24
    test eax, eax
    pop esi
    jnz ?_1491
    push 1
    push ?_5288
    push 10761
    jmp ?_1493
?_1491: mov eax, dword [esp+0CH]
    test eax, eax
    jz ?_1492
    push eax
    call ?_2627
    add esp, 4
    test eax, eax
    jz ?_1495
    mov eax, 1
    add esp, 8
    ret
?_1492:
    mov eax, dword [esp]
    push 1
    test eax, eax
    jz ?_1494
    push ?_5287
    push 10785
?_1493: push ?_5260
    call ?_0267
    add esp, 16
    mov eax, 1
    add esp, 8
    ret
?_1494: mov edx, dword [esp+8H]
    xor ecx, ecx
    mov cx, word [edx]
    push ecx
    call ?_2757
    add esp, 8
?_1495: mov eax, dword [esp+10H]
    test eax, eax
    jz ?_1496
    mov byte [eax], 1
?_1496: xor eax, eax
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
