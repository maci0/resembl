; ---- 10023535 ----
?_4844:
    push ebp
    mov ebp, esp
    push ecx
    push ecx
    push ebx
    push esi
    push edi
    xor edi, edi
    cmp dword [ebp+8H], edi
    jz ?_4846
    push 61
    push dword [ebp+8H]
    call ?_4871
    mov esi, eax
    pop ecx
    cmp esi, edi
    pop ecx
    mov dword [ebp-8H], esi
    jz ?_4846
    cmp dword [ebp+8H], esi
    jz ?_4846
    mov eax, dword [?_5565]
    xor ebx, ebx
    cmp byte [esi+1H], bl
    sete bl
    cmp eax, dword [?_5566]
    jnz ?_4845
    push eax
    call ?_4864
    pop ecx
    mov dword [?_5565], eax
?_4845: cmp eax, edi
    jnz ?_4849
    cmp dword [ebp+0CH], edi
    jz ?_4848
    cmp dword [?_5567], edi
    jz ?_4848
    call ?_4776
    test eax, eax
    jz ?_4849
?_4846: or eax, 0FFFFFFFFH
?_4847: pop edi
    pop esi
    pop ebx
    leave
    ret
?_4848: cmp ebx, edi
    jne ?_4857
    push 4
    call ?_3109
    cmp eax, edi
    pop ecx
    mov dword [?_5565], eax
    jz ?_4846
    mov dword [eax], edi
    cmp dword [?_5567], edi
    jnz ?_4849
    push 4
    call ?_3109
    cmp eax, edi
    pop ecx
    mov dword [?_5567], eax
    jz ?_4846
    mov dword [eax], edi
?_4849: sub esi, dword [ebp+8H]
    mov edi, dword [?_5565]
    mov dword [ebp-4H], edi
    push esi
    push dword [ebp+8H]
    call ?_4858
    mov esi, eax
    pop ecx
    test esi, esi
    pop ecx
    jl ?_4853
    cmp dword [edi], 0
    jz ?_4853
    test ebx, ebx
    jz ?_4852
    push dword [edi+esi*4]
    lea edi, [edi+esi*4]
    call ?_3158
    pop ecx
?_4850: cmp dword [edi], 0
    jz ?_4851
    mov eax, dword [edi+4H]
    inc esi
    mov dword [edi], eax
    add edi, 4
    jmp ?_4850
?_4851: mov eax, esi
    shl eax, 2
    push eax
    push dword [ebp-4H]
    call ?_3300
    pop ecx
    test eax, eax
    pop ecx
    jz ?_4856
    jmp ?_4855
?_4852: mov eax, dword [ebp+8H]
    mov dword [edi+esi*4], eax
    jmp ?_4856
?_4853: test ebx, ebx
    jnz ?_4857
    test esi, esi
    jge ?_4854
    neg esi
?_4854: lea eax, [esi*4+8H]
    push eax
    push edi
    call ?_3300
    pop ecx
    test eax, eax
    pop ecx
    je ?_4846
    mov ecx, dword [ebp+8H]
    mov dword [eax+esi*4], ecx
    and dword [eax+esi*4+4H], 00H
?_4855: mov dword [?_5565], eax
?_4856: cmp dword [ebp+0CH], 0
    jz ?_4857
    push dword [ebp+8H]
    call ?_3393
    inc eax
    inc eax
    push eax
    call ?_3109
    mov esi, eax
    pop ecx
    test esi, esi
    pop ecx
    jz ?_4857
    push dword [ebp+8H]
    push esi
    call ?_4074
    mov eax, esi
    pop ecx
    sub eax, dword [ebp+8H]
    pop ecx
    add eax, dword [ebp-8H]
    and byte [eax], 00H
    inc eax
    neg ebx
    sbb ebx, ebx
    not ebx
    and ebx, eax
    push ebx
    push esi
    call near [imp_SetEnvironmentVariableA]
    push esi
    call ?_3158
    pop ecx
?_4857: xor eax, eax
    jmp ?_4847
