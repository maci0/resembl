; ---- 1000FB30 ----
?_1790:
    push esi
    mov esi, dword [esp+8H]
    mov eax, dword [esi+10H]
    push eax
    call ?_2817
    add esp, 4
    test eax, eax
    jnz ?_1791
    push 1
    push ?_5332
    push 21382
    jmp ?_1792
?_1791: mov ecx, dword [?_5380]
    mov dword [esi+14H], ecx
    mov dx, word [eax]
    mov al, byte [esi+18H]
    push edx
    push eax
    call ?_2657
    add esp, 8
    test eax, eax
    jnz ?_1793
    push 1
    push ?_5331
    push 21406
?_1792: push ?_5260
    call ?_0267
    add esp, 16
    mov eax, 1
    pop esi
    ret
