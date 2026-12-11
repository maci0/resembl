; ---- 10016EE6 ----
?_2581:
    mov eax, dword [esp+8H]
    test eax, eax
    jz ?_2582
    lea edi, [eax+5DH]
    jmp ?_2584
?_2582: mov eax, dword [esp+14H]
    test eax, eax
    jz ?_2583
    lea edi, [eax+14H]
    jmp ?_2584
?_2583: mov eax, dword [esp+0CH]
    test eax, eax
    jz ?_2580
    lea edi, [eax+178H]
?_2584: mov eax, dword [edi]
    push esi
    mov esi, dword [esp+1CH]
    push esi
    push 0
    push 1
    push eax
    call ?_2482
    add esp, 16
    mov dword [esp+18H], eax
    test eax, eax
    jnz ?_2585
    push 1
    push esi
    push ebx
    call ?_2524
    mov dword [esp+24H], eax
    mov dword [eax+0EH], 0
    mov eax, dword [esp+24H]
    add esp, 12
?_2585: mov ecx, dword [esp+20H]
    mov edx, dword [eax+0EH]
    sub edx, ecx
    mov dword [eax+0EH], edx
    mov edx, dword [esp+18H]
    mov eax, dword [edx+0EH]
    test eax, eax
    jnz ?_2586
    push esi
    push edi
    call ?_2502
    add esp, 8
?_2586: pop esi
    pop edi
    mov eax, 1
    pop ebx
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
    nop
