; ---- 10008AF4 ----
?_0886:
    mov eax, dword [esp+20H]
    mov dword [esi+14H], ecx
    mov dword [esi+10H], eax
    mov eax, dword [esi+5CH]
    cmp ecx, eax
    jbe ?_0887
    mov dword [esi+14H], eax
?_0887: mov eax, dword [esi+14H]
    test eax, eax
    jbe ?_0896
?_0888: mov eax, dword [esi+8H]
    test eax, eax
    jnz ?_0890
    mov eax, dword [esi+58H]
    test eax, eax
    jbe ?_0890
    mov edi, 16384
    cmp eax, edi
    jnc ?_0889
    mov edi, eax
    test edi, edi
    jz ?_0885
?_0889: mov ecx, dword [esi+68H]
    mov eax, dword [esi+3CH]
    mov edx, dword [esi+60H]
    add ecx, eax
    push 0
    push ecx
    push edx
    call ?_3063
    add esp, 12
    test eax, eax
    jne ?_0897
    mov eax, dword [esi+60H]
    mov ecx, dword [esi]
    push eax
    push 1
    push edi
    push ecx
    call ?_3143
    add esp, 16
    cmp eax, 1
    jne ?_0897
    mov ecx, dword [esi+3CH]
    mov eax, dword [esi+58H]
    mov edx, dword [esi]
    add ecx, edi
    sub eax, edi
    mov dword [esi+3CH], ecx
    mov dword [esi+58H], eax
    mov dword [esi+4H], edx
    mov dword [esi+8H], edi
?_0890: mov eax, dword [esi+64H]
    test eax, eax
    jnz ?_0894
    mov eax, dword [esi+14H]
    mov edi, dword [esi+8H]
    cmp eax, edi
    jnc ?_0891
    mov edi, eax
?_0891: xor eax, eax
    test edi, edi
    jbe ?_0893
?_0892: mov ecx, dword [esi+4H]
    mov edx, dword [esi+10H]
    mov cl, byte [ecx+eax]
    mov byte [edx+eax], cl
    inc eax
    cmp eax, edi
    jc ?_0892
?_0893: mov edx, dword [esi+10H]
    mov eax, dword [esi+50H]
    push edi
    push edx
    push eax
    call ?_0011
    mov ecx, dword [esi+5CH]
    mov ebp, dword [esi+14H]
    mov ebx, dword [esi+10H]
    mov edx, dword [esi+4H]
    mov dword [esi+50H], eax
    mov eax, dword [esi+8H]
    sub ecx, edi
    sub eax, edi
    mov dword [esi+5CH], ecx
    mov ecx, dword [esi+18H]
    mov dword [esi+8H], eax
    mov eax, dword [esp+1CH]
    add esp, 12
    sub ebp, edi
    add ebx, edi
    add edx, edi
    add ecx, edi
    add eax, edi
    mov dword [esi+14H], ebp
    mov dword [esi+10H], ebx
    mov dword [esi+4H], edx
    mov dword [esi+18H], ecx
    mov dword [esp+10H], eax
    jmp ?_0895
?_0894: mov ebx, dword [esi+18H]
    mov ebp, dword [esi+10H]
    lea ecx, [esi+4H]
    push 2
    push ecx
    call ?_0539
    mov edi, dword [esi+18H]
    mov edx, dword [esi+50H]
    sub edi, ebx
    mov dword [esp+1CH], eax
    push edi
    push ebp
    push edx
    call ?_0011
    mov ebx, dword [esi+5CH]
    mov edx, dword [esp+24H]
    mov dword [esi+50H], eax
    mov eax, dword [esp+28H]
    add esp, 20
    sub ebx, edi
    add edx, edi
    cmp eax, 1
    mov dword [esi+5CH], ebx
    mov dword [esp+10H], edx
    jz ?_0896
    test eax, eax
    jnz ?_0898
?_0895: mov eax, dword [esi+14H]
    test eax, eax
    ja ?_0888
    mov eax, dword [esp+14H]
    test eax, eax
    jnz ?_0898
?_0896: mov eax, dword [esp+10H]
    pop edi
    pop esi
    pop ebp
    pop ebx
    add esp, 8
    ret
?_0897: pop edi
    pop esi
    pop ebp
    or eax, 0FFFFFFFFH
    pop ebx
    add esp, 8
    ret
