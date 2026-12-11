?_3171:
push esi
mov esi, dword [esp+8H]
push esi
call ?_3174
test eax, eax
pop ecx
jz ?_3172
or eax, 0FFFFFFFFH
pop esi
ret
