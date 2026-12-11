; ---- 10014691 ----
?_2238:
    push 1
    push ?_5357
    push 600
    push ?_5358
    call ?_0267
    add esp, 16
    xor eax, eax
    pop ebx
    add esp, 36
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
?_2239: push esi
    mov esi, dword [esp+8H]
    push edi
    mov eax, dword [esi]
    test ah, 60H
    jz ?_2240
    push 1
    push ?_5359
    push 612
    push ?_5358
    call ?_0267
    mov eax, dword [esp+20H]
    push eax
    mov byte [eax], 2
    jmp ?_2242
?_2240: mov edi, dword [esp+10H]
    mov ecx, dword [esi+4H]
    cmp ecx, dword [edi+14H]
    jz ?_2241
    push edi
    push esi
    mov byte [edi], 2
    call ?_1110
    add esp, 8
    inc eax
    neg eax
    sbb eax, eax
    pop edi
    neg eax
    dec eax
    pop esi
    ret
?_2241: mov ecx, dword [edi+18H]
    cmp ecx, 1
    jbe ?_2243
    push 1
    push ?_5361
    push 633
    push ?_5358
    call ?_0267
    mov byte [edi], 2
    push edi
?_2242: push esi
    call ?_1110
    add esp, 24
    inc eax
    neg eax
    sbb eax, eax
    pop edi
    neg eax
    dec eax
    pop esi
    ret
