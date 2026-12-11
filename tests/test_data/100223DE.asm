; ---- 100223DE ----
?_4615:
    push esi
    mov esi, dword [esp+8H]
    push edi
    mov edi, dword [esp+10H]
    push esi
    push dword [edi]
    push dword [esi]
    call ?_4612
    add esp, 12
    test eax, eax
    jz ?_4616
    lea eax, [esi+4H]
    push eax
    push 1
    push dword [eax]
    call ?_4612
    add esp, 12
    test eax, eax
    jz ?_4616
    inc dword [esi+8H]
?_4616: lea eax, [esi+4H]
    push eax
    push dword [edi+4H]
    push dword [eax]
    call ?_4612
    add esp, 12
    test eax, eax
    jz ?_4617
    inc dword [esi+8H]
?_4617: lea eax, [esi+8H]
    push eax
    push dword [edi+8H]
    push dword [eax]
    call ?_4612
    add esp, 12
    pop edi
    pop esi
    ret
