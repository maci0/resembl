; ---- 1000B750 ----
?_1211:
    cmp al, 28
    jc ?_1215
    cmp al, 34
    ja ?_1215
    mov al, byte [esi+169H]
    test al, al
    jz ?_1214
    mov eax, ?_5736
?_1212: mov cl, byte [eax+4H]
    mov dl, byte [esi+169H]
    cmp cl, dl
    jnz ?_1213
    mov edx, dword [eax]
    mov ecx, dword [esi+4H]
    cmp edx, ecx
    jnz ?_1213
    mov dword [eax], -1
?_1213: add eax, 24
    cmp eax, ?_5744
    jl ?_1212
?_1214: mov al, byte [?_5702+edi]
    mov byte [esi+169H], al
    jmp ?_1208
