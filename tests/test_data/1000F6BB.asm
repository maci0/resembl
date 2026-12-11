; ---- 1000F6BB ----
?_1751:
    push 29
    push 4
    push 7
    push 2
    push 0
    call ?_2482
    add esp, 20
    test eax, eax
    jz ?_1754
?_1752: mov edx, dword [eax+1CH]
    mov ecx, dword [esi+1H]
    cmp edx, ecx
    jnz ?_1753
    push eax
    call ?_2753
    add esp, 4
?_1753: call ?_2461
    test eax, eax
    jnz ?_1752
?_1754: mov eax, ?_5648
?_1755: cmp dword [eax], esi
    jnz ?_1756
    mov dword [eax], 0
?_1756: add eax, 540
    cmp eax, ?_5660
    jl ?_1755
    push esi
    call ?_2627
    mov eax, dword [esp+10H]
    add esp, 4
    test eax, eax
    jz ?_1757
    mov byte [eax], 2
    mov byte [eax+1H], 0
    mov dword [eax+6H], 0
?_1757: xor eax, eax
    pop esi
    ret
    nop
    nop
    nop
    nop
    nop
