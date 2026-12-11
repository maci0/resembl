; ---- 10016E26 ----
?_2574:
    mov eax, dword [esp+8H]
    test eax, eax
    jz ?_2575
    lea esi, [eax+5DH]
    jmp ?_2577
?_2575: mov eax, dword [esp+14H]
    test eax, eax
    jz ?_2576
    lea esi, [eax+14H]
    jmp ?_2577
?_2576: mov eax, dword [esp+0CH]
    test eax, eax
    jz ?_2573
    lea esi, [eax+178H]
?_2577: mov edi, dword [esp+18H]
    mov ecx, dword [esi]
    push edi
    push 0
    push 1
    push ecx
    call ?_2482
    add esp, 16
    mov dword [esp+14H], eax
    test eax, eax
    jz ?_2573
    mov ecx, dword [eax+0EH]
    mov edx, dword [esp+1CH]
    cmp ecx, edx
    jl ?_2573
    sub ecx, edx
    mov dword [eax+0EH], ecx
    mov edx, dword [esp+14H]
    mov eax, dword [edx+0EH]
    test eax, eax
    jg ?_2578
    push edi
    push esi
    call ?_2502
    add esp, 8
?_2578: pop edi
    mov eax, 1
    pop esi
    add esp, 8
    ret
    nop
    nop
    nop
    nop
    nop
    nop
