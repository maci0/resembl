; ---- 10017978 ----
?_2690:
    mov eax, dword [esi+5DH]
    push 2
    push 4
    push 1
    push eax
    call ?_2482
    add esp, 16
    test eax, eax
    jz ?_2692
?_2691:
    cmp word [eax], 253
    jnz ?_2692
    call ?_2461
    test eax, eax
    jnz ?_2691
?_2692: pop edi
    pop esi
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
