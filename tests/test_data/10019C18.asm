; ---- 10019C18 ----
?_2970:
    push edi
    push eax
    call ?_2951
    push esi
    push 3
    push 1
    mov edi, eax
    call ?_2609
    mov esi, eax
    add esp, 16
    test esi, esi
    jz ?_2972
?_2971: movsx ecx, byte [esi+5CH]
    push ecx
    push esi
    call ?_2943
    push esi
    add edi, eax
    call ?_2954
    add esp, 12
    add edi, eax
    call ?_2587
    mov esi, eax
    test esi, esi
    jnz ?_2971
?_2972: mov eax, edi
    pop edi
    pop esi
    ret
    nop
    nop
    nop
    nop
