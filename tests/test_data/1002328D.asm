; ---- 1002328D ----
?_4812:
    push ebp
    mov ebp, esp
    push -1
    push ?_5046
    push ?_3881
    mov eax, dword [fs:0H]
    push eax
    mov dword [fs:0H], esp
    sub esp, 48
    push ebx
    push esi
    push edi
    mov dword [ebp-18H], esp
    xor ebx, ebx
    cmp dword [?_5627], ebx
    push 1
    pop edi
    jnz ?_4814
    push edi
    mov eax, ?_4967
    push eax
    push edi
    push eax
    push ebx
    push ebx
    call near [imp_CompareStringW]
    test eax, eax
    jz ?_4813
    mov dword [?_5627], edi
    jmp ?_4814
?_4813: push edi
    mov eax, ?_4966
    push eax
    push edi
    push eax
    push ebx
    push ebx
    call near [imp_CompareStringA]
    test eax, eax
    je ?_4838
    mov dword [?_5627], 2
?_4814: mov esi, dword [ebp+14H]
    cmp esi, ebx
    jle ?_4815
    push esi
    push dword [ebp+10H]
    call ?_4840
    pop ecx
    pop ecx
    mov esi, eax
    mov dword [ebp+14H], esi
?_4815: cmp dword [ebp+1CH], ebx
    jle ?_4816
    push dword [ebp+1CH]
    push dword [ebp+18H]
    call ?_4840
    pop ecx
    pop ecx
    mov dword [ebp+1CH], eax
?_4816: mov eax, dword [?_5627]
    cmp eax, 2
    jnz ?_4817
    push dword [ebp+1CH]
    push dword [ebp+18H]
    push esi
    push dword [ebp+10H]
    push dword [ebp+0CH]
    push dword [ebp+8H]
    call near [imp_CompareStringA]
    jmp ?_4839
?_4817: cmp eax, edi
    jne ?_4838
    cmp dword [ebp+20H], ebx
    jnz ?_4818
    mov eax, dword [?_5590]
    mov dword [ebp+20H], eax
?_4818: cmp esi, ebx
    jz ?_4819
    cmp dword [ebp+1CH], ebx
    jne ?_4831
?_4819: cmp esi, dword [ebp+1CH]
    jnz ?_4822
?_4820: push 2
?_4821: pop eax
    jmp ?_4839
?_4822: cmp dword [ebp+1CH], edi
    jle ?_4824
?_4823: mov eax, edi
    jmp ?_4839
?_4824: cmp esi, edi
    jg ?_4827
    lea eax, [ebp-3CH]
    push eax
    push dword [ebp+20H]
    call near [imp_GetCPInfo]
    test eax, eax
    je ?_4838
    cmp esi, ebx
    jle ?_4828
    cmp dword [ebp-3CH], 2
    jc ?_4827
    lea eax, [ebp-36H]
    cmp byte [ebp-36H], bl
    jz ?_4827
?_4825: mov dl, byte [eax+1H]
    cmp dl, bl
    jz ?_4827
    mov ecx, dword [ebp+10H]
    mov cl, byte [ecx]
    cmp cl, byte [eax]
    jc ?_4826
    cmp cl, dl
    jbe ?_4820
?_4826: inc eax
    inc eax
    cmp byte [eax], bl
    jnz ?_4825
?_4827: push 3
    jmp ?_4821
?_4828: cmp dword [ebp+1CH], ebx
    jle ?_4831
    cmp dword [ebp-3CH], 2
    jc ?_4823
    lea eax, [ebp-36H]
    cmp byte [ebp-36H], bl
    jz ?_4823
?_4829: mov dl, byte [eax+1H]
    cmp dl, bl
    jz ?_4823
    mov ecx, dword [ebp+18H]
    mov cl, byte [ecx]
    cmp cl, byte [eax]
    jc ?_4830
    cmp cl, dl
    jbe ?_4820
?_4830: inc eax
    inc eax
    cmp byte [eax], bl
    jnz ?_4829
    jmp ?_4823
?_4831: push ebx
    push ebx
    push esi
    push dword [ebp+10H]
    push 9
    push dword [ebp+20H]
    call near [imp_MultiByteToWideChar]
    mov dword [ebp-1CH], eax
    cmp eax, ebx
    je ?_4838
    mov dword [ebp-4H], ebx
    add eax, eax
    add eax, 3
    and al, 0FFFFFFFCH
    call ?_3168
    mov dword [ebp-18H], esp
    mov eax, esp
    mov dword [ebp-24H], eax
    or dword [ebp-4H], 0FFFFFFFFH
    jmp ?_4834
?_4832: push 1
    pop eax
    ret
?_4833: mov esp, dword [ebp-18H]
    xor ebx, ebx
    mov dword [ebp-24H], ebx
    or dword [ebp-4H], 0FFFFFFFFH
    mov esi, dword [ebp+14H]
    push 1
    pop edi
?_4834: cmp dword [ebp-24H], ebx
    je ?_4838
    push dword [ebp-1CH]
    push dword [ebp-24H]
    push esi
    push dword [ebp+10H]
    push edi
    push dword [ebp+20H]
    mov esi, dword [imp_MultiByteToWideChar]
    call esi
    test eax, eax
    jz ?_4838
    push ebx
    push ebx
    push dword [ebp+1CH]
    push dword [ebp+18H]
    push 9
    push dword [ebp+20H]
    call esi
    mov esi, eax
    mov dword [ebp-20H], esi
    cmp esi, ebx
    jz ?_4838
    mov dword [ebp-4H], edi
    lea eax, [esi+esi]
    add eax, 3
    and al, 0FFFFFFFCH
    call ?_3168
    mov dword [ebp-18H], esp
    mov edi, esp
    mov dword [ebp-28H], edi
    or dword [ebp-4H], 0FFFFFFFFH
    jmp ?_4837
?_4835: push 1
    pop eax
    ret
?_4836: mov esp, dword [ebp-18H]
    xor ebx, ebx
    xor edi, edi
    or dword [ebp-4H], 0FFFFFFFFH
    mov esi, dword [ebp-20H]
?_4837: cmp edi, ebx
    jz ?_4838
    push esi
    push edi
    push dword [ebp+1CH]
    push dword [ebp+18H]
    push 1
    push dword [ebp+20H]
    call near [imp_MultiByteToWideChar]
    test eax, eax
    jz ?_4838
    push esi
    push edi
    push dword [ebp-1CH]
    push dword [ebp-24H]
    push dword [ebp+0CH]
    push dword [ebp+8H]
    call near [imp_CompareStringW]
    jmp ?_4839
?_4838: xor eax, eax
?_4839: lea esp, [ebp-4CH]
    mov ecx, dword [ebp-10H]
    mov dword [fs:0H], ecx
    pop edi
    pop esi
    pop ebx
    leave
    ret
