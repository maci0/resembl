; ---- 10016D66 ----
?_2567:
    mov eax, dword [esp+0CH]
    test eax, eax
    jz ?_2568
    add eax, 93
    jmp ?_2570
?_2568: mov eax, dword [esp+8H]
    test eax, eax
    jz ?_2569
    add eax, 20
    jmp ?_2570
?_2569: mov eax, dword [esp+10H]
    test eax, eax
    je ?_2565
    add eax, 376
?_2570: mov eax, dword [eax]
    push esi
    push 0
    push 1
    push eax
    call ?_2482
    add esp, 16
    mov dword [esp+8H], eax
    test eax, eax
    jnz ?_2571
    mov ecx, dword [esp+220H]
    push ecx
    push esi
    push edi
    call ?_2524
    add esp, 12
    pop edi
    pop esi
    add esp, 524
    ret
