; ---- 100236BC ----
?_4858:
    push esi
    mov esi, dword [?_5565]
    push edi
    mov eax, dword [esi]
    test eax, eax
    jz ?_4861
    mov edi, dword [esp+10H]
?_4859: push edi
    push eax
    push dword [esp+14H]
    call ?_4773
    add esp, 12
    test eax, eax
    jnz ?_4860
    mov eax, dword [esi]
    mov al, byte [eax+edi]
    cmp al, 61
    jz ?_4863
    test al, al
    jz ?_4863
?_4860: mov eax, dword [esi+4H]
    add esi, 4
    test eax, eax
    jnz ?_4859
?_4861: mov eax, esi
    sub eax, dword [?_5565]
    sar eax, 2
    neg eax
?_4862: pop edi
    pop esi
    ret
