; ---- 1000E690 ----
?_1602:
    push esi
    mov esi, dword [esp+8H]
    mov eax, dword [esi+10H]
    push eax
    push esi
    call ?_1389
    push eax
    lea ecx, [esp+14H]
    push 0
    push ecx
    push 0
    mov dword [esi+10H], eax
    call ?_2425
    add esp, 24
    test eax, eax
    jnz ?_1603
    push 1
    push ?_5310
    push 12619
    jmp ?_1604
?_1603: mov eax, dword [esp+8H]
    mov cx, word [eax]
    cmp cx, 42
    jz ?_1605
    cmp cx, 278
    jz ?_1605
    push 1
    push ?_5309
    push 12629
?_1604: push ?_5260
    call ?_0267
    add esp, 16
    mov eax, 1
    pop esi
    ret
