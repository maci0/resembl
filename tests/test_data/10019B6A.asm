?_2961:
mov eax, dword [esp]
test eax, eax
jz ?_2962
mov ax, word [eax+27H]
pop ecx
ret
