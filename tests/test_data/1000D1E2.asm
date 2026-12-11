; ---- 1000D1E2 ----
?_1454:
    cmp eax, 1668048242
    jnz ?_1449
    mov ecx, dword [esi+18H]
    push ecx
    push 1
    push 1
    call ?_2609
    add esp, 12
    test eax, eax
    je ?_1449
    mov cx, word [eax+27H]
    cmp cx, -1
    jz ?_1455
    and ecx, 0FFFFH
    lea ecx, [ecx+ecx*2]
    lea ecx, [ecx+ecx*4]
    lea edx, [ecx+ecx*8]
    lea ecx, [?_5632+edx*4]
    test ecx, ecx
    jz ?_1455
    cmp ecx, dword [?_5547]
    jz ?_1455
    mov dl, byte [ecx+8H]
    test dl, dl
    jz ?_1455
    cmp byte [ecx+2H], 15
    jne ?_1449
?_1455: mov eax, dword [eax+5DH]
    push 301
    push 0
    push 6
    push 2
    push eax
    call ?_2482
    add esp, 20
    neg eax
    sbb eax, eax
    inc eax
    pop esi
    ret
    nop
    nop
    nop
