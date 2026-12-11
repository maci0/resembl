; ---- 10022F83 ----
?_4776:
    push ecx
    push ebx
    push ebp
    push esi
    mov esi, dword [?_5567]
    push edi
    xor edi, edi
    mov eax, dword [esi]
    cmp eax, edi
    jz ?_4778
    mov ebx, dword [imp_WideCharToMultiByte]
?_4777: push edi
    push edi
    push edi
    push edi
    push -1
    push eax
    push edi
    push 1
    call ebx
    mov ebp, eax
    cmp ebp, edi
    jz ?_4780
    push ebp
    call ?_3109
    cmp eax, edi
    pop ecx
    mov dword [esp+10H], eax
    jz ?_4780
    push edi
    push edi
    push ebp
    push eax
    push -1
    push dword [esi]
    push edi
    push 1
    call ebx
    test eax, eax
    jz ?_4780
    push edi
    push dword [esp+14H]
    call ?_4844
    mov eax, dword [esi+4H]
    add esi, 4
    pop ecx
    cmp eax, edi
    pop ecx
    jnz ?_4777
?_4778: xor eax, eax
?_4779: pop edi
    pop esi
    pop ebp
    pop ebx
    pop ecx
    ret
