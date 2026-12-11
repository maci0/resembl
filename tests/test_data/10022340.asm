; ---- 10022340 ----
?_4605:
    cmp dword [?_5817], 0
    push ebx
    push esi
    mov esi, dword [?_5565]
    push edi
    jz ?_4610
    test esi, esi
    jnz ?_4606
    cmp dword [?_5567], esi
    jz ?_4610
    call ?_4776
    test eax, eax
    jnz ?_4610
    mov esi, dword [?_5565]
    test esi, esi
    jz ?_4610
?_4606: mov ebx, dword [esp+10H]
    test ebx, ebx
    jz ?_4610
    push ebx
    call ?_3393
    pop ecx
    mov edi, eax
?_4607: mov eax, dword [esi]
    test eax, eax
    jz ?_4610
    push eax
    call ?_3393
    cmp eax, edi
    pop ecx
    jbe ?_4608
    mov eax, dword [esi]
    cmp byte [eax+edi], 61
    jnz ?_4608
    push edi
    push ebx
    push eax
    call ?_4773
    add esp, 12
    test eax, eax
    jz ?_4609
?_4608: add esi, 4
    jmp ?_4607
?_4609: mov eax, dword [esi]
    lea eax, [eax+edi+1H]
    jmp ?_4611
?_4610: xor eax, eax
?_4611: pop edi
    pop esi
    pop ebx
    ret
